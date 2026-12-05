from typing import Any, Protocol

import httpx

try:
    from qdrant_client.models import Distance, PointStruct, VectorParams
except ImportError:  # pragma: no cover - fallback when running bare unit tests without qdrant_client
    Distance = None
    PointStruct = None
    VectorParams = None

from app.core.config import settings
from app.pipeline.chunking import ChunkData


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class OpenAIEmbeddingProvider:
    """Lightweight HTTP embedding provider (works with OpenAI, Ollama, LM Studio, or vLLM)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.model = model or settings.embedding_model
        self.base_url = (base_url or settings.embedding_base_url).rstrip("/")

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key and "api.openai.com" in self.base_url:
            raise RuntimeError("LLM_API_KEY is required for OpenAI embeddings")

        token = self.api_key or "local-llm"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.base_url}/embeddings",
                json={"model": self.model, "input": texts},
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()["data"]
        data.sort(key=lambda item: item["index"])
        return [item["embedding"] for item in data]


def ensure_collection(client: Any, collection_name: str, vector_size: int) -> None:
    if not client.collection_exists(collection_name):
        vectors_cfg = (
            VectorParams(size=vector_size, distance=Distance.COSINE)
            if VectorParams is not None and Distance is not None
            else {"size": vector_size, "distance": "Cosine"}
        )
        client.create_collection(
            collection_name=collection_name,
            vectors_config=vectors_cfg,
        )


def index_lecture_chunks(
    lecture_id: str,
    chunks: list[ChunkData],
    embedder: EmbeddingProvider,
    qdrant: Any,
    collection_name: str | None = None,
) -> int:
    """Embed chunks and upsert them into Qdrant using chunk UUIDs as point IDs."""
    if not chunks:
        return 0
    col = collection_name or settings.qdrant_collection
    vectors = embedder.embed([c.text for c in chunks])
    ensure_collection(qdrant, col, len(vectors[0]))

    points = []
    for chunk, vec in zip(chunks, vectors, strict=True):
        payload = {
            "lecture_id": lecture_id,
            "chunk_id": chunk.id,
            "order_idx": chunk.order_idx,
            "start_sec": chunk.start_sec,
            "end_sec": chunk.end_sec,
        }
        if PointStruct is not None:
            points.append(PointStruct(id=chunk.id, vector=vec, payload=payload))
        else:
            points.append({"id": chunk.id, "vector": vec, "payload": payload})

    qdrant.upsert(collection_name=col, points=points)
    return len(points)
