from typing import Protocol

from app.core.exceptions import AppError

# Size of every stored vector. Changing it needs a new migration and a re-ingest.
EMBEDDING_DIM = 384


class EmbeddingError(AppError):
    status_code = 503
    code = "embeddings_unavailable"
    message = "The search service is not available right now. Please try again."


class EmbeddingClient(Protocol):
    model: str  # stored with each chunk: vectors of different models never mix

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...
