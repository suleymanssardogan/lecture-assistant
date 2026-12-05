import json
import time
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import LLMCall

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Raised when LLM invocation or structured output validation fails."""


class LLMProvider(Protocol):
    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        temperature: float = 0.1,
    ) -> tuple[str, int, int]:
        """Return (raw_json_text, input_tokens, output_tokens)."""
        ...


class OpenAICompatibleProvider:
    """Minimal HTTP provider for OpenAI, Ollama, LM Studio, or vLLM (/v1/chat/completions)."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        temperature: float = 0.1,
    ) -> tuple[str, int, int]:
        if not self.api_key and "api.openai.com" in self.base_url:
            raise LLMError("LLM_API_KEY is required for OpenAI cloud API")

        payload = {
            "model": model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        token = self.api_key or "local-llm"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            if resp.status_code >= 400:
                raise LLMError(f"LLM API error {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return (
            content,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )


class LLMClient:
    """Single entry point for all LLM calls with schema validation, retries, and DB logging."""

    def __init__(
        self,
        provider: LLMProvider | None = None,
        model: str | None = None,
        max_retries: int = 2,
    ) -> None:
        self.provider = provider or OpenAICompatibleProvider(api_key=settings.llm_api_key)
        self.model = model or settings.llm_model
        self.max_retries = max_retries

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        stage: str,
        db: Session | None = None,
        job_id: str | None = None,
        temperature: float = 0.1,
    ) -> T:
        schema_hint = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        full_system = f"{system_prompt}\n\nJSON Schema:\n{schema_hint}"

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            raw_text, in_tokens, out_tokens = self.provider.chat_json(
                system_prompt=full_system,
                user_prompt=user_prompt,
                model=self.model,
                temperature=temperature,
            )
            duration_ms = int((time.perf_counter() - t0) * 1000)

            if db is not None and job_id is not None:
                db.add(
                    LLMCall(
                        job_id=job_id,
                        stage=stage,
                        model=self.model,
                        input_tokens=in_tokens,
                        output_tokens=out_tokens,
                        duration_ms=duration_ms,
                    )
                )
                db.flush()

            try:
                return response_model.model_validate_json(raw_text)
            except ValidationError as exc:
                last_err = exc
                if attempt >= self.max_retries:
                    break

        raise LLMError(f"Structured output validation failed after retries: {last_err}")
