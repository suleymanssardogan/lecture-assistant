import os
from pathlib import Path

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:  # pragma: no cover - fallback for bare local test runs
    from pydantic import BaseModel

    class BaseSettings(BaseModel):  # type: ignore[no-redef]
        def __init__(self, **data):
            super().__init__(**data)
            for name, field in self.__class__.model_fields.items():
                env_val = os.getenv(name.upper())
                if env_val is not None:
                    setattr(self, name, field.annotation(env_val) if callable(field.annotation) else env_val)

    def SettingsConfigDict(**kwargs):  # type: ignore[no-redef]
        return kwargs


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"

    upload_dir: Path = Path("./data/uploads")
    audio_dir: Path = Path("./data/audio")
    max_upload_mb: int = 500
    max_duration_sec: int = 14400  # 4 hours

    database_url: str = "sqlite:///./data/lecture_assistant.db"
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "lecture_chunks"

    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    llm_provider: str = "openai"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"


settings = Settings()
