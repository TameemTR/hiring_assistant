from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.db.session import SessionDep
from app.integrations.embeddings.factory import get_embedding_client
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService


def build_knowledge_service(session) -> KnowledgeService:
    """Also used by the ingest script, outside a web request."""
    settings = get_settings()
    return KnowledgeService(
        KnowledgeRepository(session),
        get_embedding_client(),
        top_k=settings.RAG_TOP_K,
        min_similarity=settings.min_similarity,
    )


def get_knowledge_service(session: SessionDep) -> KnowledgeService:
    return build_knowledge_service(session)


KnowledgeServiceDep = Annotated[KnowledgeService, Depends(get_knowledge_service)]
