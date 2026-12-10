"""OpenAI embeddings, for hosts that can't run the local service (Render)."""

from langchain_openai import OpenAIEmbeddings

from app.integrations.embeddings.base import EMBEDDING_DIM


def build_openai_embeddings(api_key: str, model: str) -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=model,
        api_key=api_key,
        dimensions=EMBEDDING_DIM,  # same size as the local model
        max_retries=1,
        request_timeout=30,
        check_embedding_ctx_length=False,  # chunks are short, no tiktoken needed
    )
