from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.knowledge.models import KnowledgeChunk


class KnowledgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_document(
        self, document: str, chunks: list[KnowledgeChunk]
    ) -> None:
        await self.delete_document(document)
        self.session.add_all(chunks)
        await self.session.flush()

    async def delete_document(self, document: str) -> int:
        result = await self.session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.document == document)
        )
        return result.rowcount

    async def list_documents(self) -> list[tuple[str, int, datetime]]:
        result = await self.session.execute(
            select(
                KnowledgeChunk.document,
                func.count(),
                func.max(KnowledgeChunk.updated_at),
            )
            .group_by(KnowledgeChunk.document)
            .order_by(KnowledgeChunk.document)
        )
        return [(name, count, updated) for name, count, updated in result.all()]

    async def nearest(
        self, vector: list[float], *, model: str, limit: int
    ) -> list[tuple[KnowledgeChunk, float]]:
        distance = KnowledgeChunk.embedding.cosine_distance(vector)
        result = await self.session.execute(
            select(KnowledgeChunk, 1 - distance)
            .where(KnowledgeChunk.embedding_model == model)
            .order_by(distance)
            .limit(limit)
        )
        return [(chunk, float(similarity)) for chunk, similarity in result.all()]
