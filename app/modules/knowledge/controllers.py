from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.auth.dependencies import StaffUser
from app.modules.knowledge.dependencies import KnowledgeServiceDep
from app.modules.knowledge.schemas import SearchResponse

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/search", response_model=SearchResponse)
async def search(
    q: Annotated[str, Query(min_length=3, max_length=300)],
    service: KnowledgeServiceDep,
    user: StaffUser,
):
    """See which policy chunks a question retrieves (no AI answer)."""
    return await service.search(q)
