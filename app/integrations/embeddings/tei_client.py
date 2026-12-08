"""Local embedding service (Hugging Face Text Embeddings Inference). Free."""

import logging

import httpx

from app.integrations.embeddings.base import EmbeddingError

# BGE models expect this in front of a search question, not in front of documents.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
BATCH_SIZE = 16

logger = logging.getLogger("uvicorn.error")


class TEIClient:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url
        self.model = model

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=60) as client:
                for start in range(0, len(texts), BATCH_SIZE):
                    response = await client.post(
                        "/embed",
                        json={
                            "inputs": texts[start : start + BATCH_SIZE],
                            "truncate": True,
                        },
                    )
                    response.raise_for_status()
                    vectors.extend(response.json())
        except httpx.HTTPError as exc:
            logger.warning("Embedding service failed: %s", type(exc).__name__)
            raise EmbeddingError() from None
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([QUERY_PREFIX + text]))[0]
