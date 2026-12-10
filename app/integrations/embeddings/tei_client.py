"""Local Hugging Face TEI service as a LangChain Embeddings class. Free."""

import httpx
from langchain_core.embeddings import Embeddings

# BGE needs this prefix on queries only
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
BATCH_SIZE = 16


class TEIEmbeddings(Embeddings):
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(base_url=self.base_url, timeout=60) as client:
            for start in range(0, len(texts), BATCH_SIZE):
                response = await client.post(
                    "/embed", json={"inputs": texts[start : start + BATCH_SIZE], "truncate": True}
                )
                response.raise_for_status()
                vectors.extend(response.json())
        return vectors

    async def aembed_query(self, text: str) -> list[float]:
        return (await self.aembed_documents([QUERY_PREFIX + text]))[0]

    # sync versions, the base class needs them
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        with httpx.Client(base_url=self.base_url, timeout=60) as client:
            for start in range(0, len(texts), BATCH_SIZE):
                response = client.post(
                    "/embed", json={"inputs": texts[start : start + BATCH_SIZE], "truncate": True}
                )
                response.raise_for_status()
                vectors.extend(response.json())
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([QUERY_PREFIX + text])[0]
