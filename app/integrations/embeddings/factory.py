from functools import lru_cache

from app.core.config import get_settings
from app.integrations.embeddings.base import EmbeddingClient
from app.integrations.embeddings.openai_client import OpenAIEmbeddingClient
from app.integrations.embeddings.tei_client import TEIClient


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    settings = get_settings()
    if settings.EMBEDDINGS_PROVIDER == "openai":
        return OpenAIEmbeddingClient(
            api_key=settings.LLM_API_KEY.get_secret_value(),
            model=settings.OPENAI_EMBEDDINGS_MODEL,
        )
    return TEIClient(settings.EMBEDDINGS_URL, settings.EMBEDDINGS_MODEL)
