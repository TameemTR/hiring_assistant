"""Ingest (chunk, embed, store) and search. Upload and the script both use this."""

import re

from app.core.exceptions import InvalidInputError, NotFoundError
from app.integrations.embeddings.base import EmbeddingClient
from app.modules.knowledge.models import KnowledgeChunk
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.schemas import PolicyDocument, SearchHit, SearchResponse

MAX_CHUNK_CHARS = 900
HEADING = re.compile(r"^#{1,3}\s+(.*)$")


def chunk_text(text: str) -> list[tuple[str, str]]:
    """Split by headings; cut long sections at paragraph ends."""
    sections: list[tuple[str, list[str]]] = [("General", [])]
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            sections.append((match.group(1).strip()[:200], []))
        else:
            sections[-1][1].append(line)

    chunks: list[tuple[str, str]] = []
    for title, lines in sections:
        buffer = ""
        for paragraph in re.split(r"\n\s*\n", "\n".join(lines)):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            if buffer and len(buffer) + len(paragraph) > MAX_CHUNK_CHARS:
                chunks.append((title, buffer))
                buffer = ""
            while len(paragraph) > MAX_CHUNK_CHARS:
                chunks.append((title, paragraph[:MAX_CHUNK_CHARS]))
                paragraph = paragraph[MAX_CHUNK_CHARS:]
            buffer = f"{buffer}\n\n{paragraph}".strip()
        if buffer:
            chunks.append((title, buffer))
    return chunks


class KnowledgeService:
    def __init__(
        self,
        knowledge: KnowledgeRepository,
        embedder: EmbeddingClient,
        *,
        top_k: int,
        min_similarity: float,
    ) -> None:
        self.knowledge = knowledge
        self.embedder = embedder
        self.top_k = top_k
        self.min_similarity = min_similarity

    async def ingest_document(self, name: str, text: str) -> int:
        """Store one document. Ingesting the same name again replaces it."""
        pieces = chunk_text(text)
        if not pieces:
            raise InvalidInputError("The document has no text.")
        vectors = await self.embedder.embed_documents(
            [f"{section}\n{content}" for section, content in pieces]
        )
        await self.knowledge.replace_document(
            name,
            [
                KnowledgeChunk(
                    document=name,
                    position=position,
                    section=section,
                    content=content,
                    embedding=vector,
                    embedding_model=self.embedder.model,
                )
                for position, ((section, content), vector) in enumerate(
                    zip(pieces, vectors, strict=True)
                )
            ],
        )
        return len(pieces)

    async def search(self, query: str) -> SearchResponse:
        vector = await self.embedder.embed_query(query)
        rows = await self.knowledge.nearest(
            vector, model=self.embedder.model, limit=self.top_k
        )
        hits = [
            SearchHit(
                document=chunk.document,
                section=chunk.section,
                content=chunk.content,
                similarity=round(similarity, 3),
            )
            for chunk, similarity in rows
            # The nearest chunk is not always relevant: drop weak matches.
            if similarity >= self.min_similarity
        ]
        return SearchResponse(found=bool(hits), results=hits)

    async def list_documents(self) -> list[PolicyDocument]:
        return [
            PolicyDocument(name=name, chunks=count, updated_at=updated)
            for name, count, updated in await self.knowledge.list_documents()
        ]

    async def delete_document(self, name: str) -> None:
        if not await self.knowledge.delete_document(name):
            raise NotFoundError("Policy document not found.")
