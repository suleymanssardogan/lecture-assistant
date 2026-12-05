"""Run the FastAPI backend locally without Docker/Redis/Qdrant for quick E2E demos.

Usage (from backend/):
    python3 scripts/run_local_demo.py
"""

from __future__ import annotations

import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Lightweight in-process Celery shim if celery is not installed locally
if "celery" not in sys.modules:
    celery_mod = types.ModuleType("celery")

    class _InlineTask:
        def __init__(self, fn):
            self.fn = fn

        def __call__(self, *args, **kwargs):
            return self.fn(*args, **kwargs)

        def delay(self, *args, **kwargs):
            return self.fn(*args, **kwargs)

        def s(self, *args, **kwargs):
            return (self.fn, args, kwargs)

    class _InlineCelery:
        def __init__(self, *args, **kwargs):
            self.conf = {}

        def task(self, *args, **kwargs):
            return lambda fn: _InlineTask(fn)

    def _inline_chord(header):
        def _run(callback_tuple):
            results = [fn(*args, **kwargs) for fn, args, kwargs in header]
            cb_fn, cb_args, cb_kwargs = callback_tuple
            return cb_fn(results, *cb_args, **cb_kwargs)

        return _run

    celery_mod.Celery = _InlineCelery
    celery_mod.chord = _inline_chord
    sys.modules["celery"] = celery_mod


@dataclass
class _Hit:
    id: str


@dataclass
class _QueryResp:
    points: list[_Hit]


class _InMemoryQdrant:
    def __init__(self) -> None:
        self.collections: dict[str, list[dict]] = {}

    def collection_exists(self, name: str) -> bool:
        return name in self.collections

    def create_collection(self, collection_name: str, vectors_config) -> None:
        self.collections[collection_name] = []

    def upsert(self, collection_name: str, points: list) -> None:
        col = self.collections.setdefault(collection_name, [])
        for p in points:
            pid = p["id"] if isinstance(p, dict) else p.id
            payload = p["payload"] if isinstance(p, dict) else p.payload
            col.append({"id": pid, "payload": payload})

    def query_points(self, collection_name: str, query, query_filter, limit: int):
        items = self.collections.get(collection_name, [])
        if query_filter is not None:
            lid = query_filter["lecture_id"] if isinstance(query_filter, dict) else query_filter.must[0].match.value
            items = [i for i in items if i["payload"]["lecture_id"] == lid]
        return _QueryResp(points=[_Hit(id=i["id"]) for i in items[:limit]])


_QDRANT = _InMemoryQdrant()


class _DemoEmbedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


class _DemoLLMProvider:
    """Extractive fallback when LLM_API_KEY is not set, so E2E works offline."""

    def chat_json(self, system_prompt: str, user_prompt: str, model: str, temperature: float = 0.1):
        if "Soru:" in user_prompt:
            # Extract first chunk_id and first sentence from prompt for grounded demo answer
            lines = [ln.strip() for ln in user_prompt.splitlines() if ln.strip()]
            chunk_id = ""
            quote = ""
            for idx, ln in enumerate(lines):
                if ln.startswith("[chunk_id="):
                    chunk_id = ln.split("chunk_id=")[1].split("|")[0].strip()
                    if idx + 1 < len(lines):
                        quote = lines[idx + 1][:120]
                    break
            payload = {
                "answer": f"Kayıtta geçen bilgi: {quote}",
                "citations": [{"chunk_id": chunk_id, "quote": quote}] if chunk_id and quote else [],
                "grounded": bool(chunk_id and quote),
            }
            return json.dumps(payload, ensure_ascii=False), 180, 55

        # Chunk analysis fallback
        transcript_part = user_prompt.split("Transkript:\n")[-1].strip()
        first_sentence = transcript_part.split(".")[0].strip() or transcript_part[:100]
        actions = []
        lower = transcript_part.lower()
        if any(k in lower for k in ("karar", "ödev", "odev", "sınav", "sinav", "teslim", "yapacağız", "olacak")):
            kind = "karar" if "karar" in lower else ("sinav" if "sınav" in lower or "sinav" in lower else "gorev")
            actions.append(
                {
                    "kind": kind,
                    "text": first_sentence[:140],
                    "due_text": "gelecek perşembe" if "perşembe" in lower else None,
                    "source_quote": first_sentence[:140],
                    "start_sec": 0.0,
                }
            )
        payload = {
            "summary": first_sentence[:180],
            "concepts": [
                {
                    "term": "Ana Konu",
                    "definition": first_sentence[:160],
                    "source_quote": first_sentence[:140],
                    "start_sec": 0.0,
                }
            ],
            "actions": actions,
        }
        return json.dumps(payload, ensure_ascii=False), 240, 90


def main() -> None:
    import uvicorn
    from app.core.config import settings
    from app.llm.client import LLMClient
    from app.main import app, get_embedder, get_llm_client, get_qdrant_client
    import app.tasks as tasks_mod

    # Patch tasks module to use in-memory Qdrant + Demo LLM/Embedder if no API key
    if not settings.llm_api_key:
        tasks_mod.LLMClient = lambda: LLMClient(provider=_DemoLLMProvider(), model="local-demo")  # type: ignore[assignment]
        tasks_mod.OpenAIEmbeddingProvider = _DemoEmbedder  # type: ignore[assignment]

        app.dependency_overrides[get_llm_client] = lambda: LLMClient(
            provider=_DemoLLMProvider(), model="local-demo"
        )
        app.dependency_overrides[get_embedder] = _DemoEmbedder

    app.dependency_overrides[get_qdrant_client] = lambda: _QDRANT

    # Patch QdrantClient inside tasks.py reduce_and_index_task
    fake_qdrant_mod = types.ModuleType("qdrant_client")
    fake_qdrant_mod.QdrantClient = lambda *a, **kw: _QDRANT
    sys.modules["qdrant_client"] = fake_qdrant_mod

    import os
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
