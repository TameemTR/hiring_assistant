"""OpenAI embeddings, for hosts that cannot run the local service."""

import logging

import openai
from openai import AsyncOpenAI

from app.integrations.embeddings.base import EMBEDDING_DIM, EmbeddingError

logger = logging.getLogger("uvicorn.error")


class OpenAIEmbeddingClient:
    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self._client = AsyncOpenAI(api_key=api_key, timeout=30, max_retries=1)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            response = await self._client.embeddings.create(
                model=self.model, input=texts, dimensions=EMBEDDING_DIM
            )
        except openai.OpenAIError as exc:
            logger.warning("OpenAI embeddings failed: %s", type(exc).__name__)
            raise EmbeddingError() from None
        return [item.embedding for item in response.data]

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]
