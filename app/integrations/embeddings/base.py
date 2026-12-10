import logging

import httpx
import openai
from langchain_core.embeddings import Embeddings

from app.core.exceptions import AppError

# vector size; changing it needs a migration and a re-ingest
EMBEDDING_DIM = 384

logger = logging.getLogger("uvicorn.error")


class EmbeddingError(AppError):
    status_code = 503
    code = "embeddings_unavailable"
    message = "The search service is not available right now. Please try again."


class Embedder:
    """Wraps a LangChain Embeddings object and keeps the model name."""

    def __init__(self, embeddings: Embeddings, model: str) -> None:
        self.embeddings = embeddings
        self.model = model  # saved with each chunk so models never mix

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            return await self.embeddings.aembed_documents(texts)
        except (httpx.HTTPError, openai.OpenAIError) as exc:
            logger.warning("Embedding call failed: %s", type(exc).__name__)
            raise EmbeddingError() from None

    async def embed_query(self, text: str) -> list[float]:
        try:
            return await self.embeddings.aembed_query(text)
        except (httpx.HTTPError, openai.OpenAIError) as exc:
            logger.warning("Embedding call failed: %s", type(exc).__name__)
            raise EmbeddingError() from None
