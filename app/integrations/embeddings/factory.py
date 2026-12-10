from functools import lru_cache

from app.core.config import get_settings
from app.integrations.embeddings.base import Embedder
from app.integrations.embeddings.openai_client import build_openai_embeddings
from app.integrations.embeddings.tei_client import TEIEmbeddings


@lru_cache
def get_embedder() -> Embedder:
    settings = get_settings()
    if settings.EMBEDDINGS_PROVIDER == "openai":
        embeddings = build_openai_embeddings(
            settings.LLM_API_KEY.get_secret_value(), settings.OPENAI_EMBEDDINGS_MODEL
        )
        return Embedder(embeddings, settings.OPENAI_EMBEDDINGS_MODEL)
    return Embedder(TEIEmbeddings(settings.EMBEDDINGS_URL), settings.EMBEDDINGS_MODEL)
