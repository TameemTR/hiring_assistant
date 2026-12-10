"""Split, embed, store and search policy docs."""

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.core.exceptions import InvalidInputError, NotFoundError
from app.integrations.embeddings.base import Embedder
from app.modules.knowledge.models import KnowledgeChunk
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.schemas import PolicyDocument, SearchHit, SearchResponse

MAX_CHUNK_CHARS = 900

header_splitter = MarkdownHeaderTextSplitter(
    headers_to_split_on=[("#", "h1"), ("##", "h2"), ("###", "h3")]
)
size_splitter = RecursiveCharacterTextSplitter(chunk_size=MAX_CHUNK_CHARS, chunk_overlap=100)


def chunk_text(text: str) -> list[tuple[str, str]]:
    """Split by headings, then by size. Returns (section, content)."""
    docs = size_splitter.split_documents(header_splitter.split_text(text))
    chunks = []
    for doc in docs:
        meta = doc.metadata
        section = meta.get("h3") or meta.get("h2") or meta.get("h1") or "General"
        if doc.page_content.strip():
            chunks.append((section[:200], doc.page_content.strip()))
    return chunks


class KnowledgeService:
    def __init__(
        self,
        knowledge: KnowledgeRepository,
        embedder: Embedder,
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
            # nearest isn't always relevant, drop weak matches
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
