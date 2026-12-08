from fastapi import APIRouter

from app.modules.auth.dependencies import StaffUser
from app.modules.chat.dependencies import ChatServiceDep
from app.modules.chat.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(data: ChatRequest, service: ChatServiceDep, user: StaffUser):
    """Talk to the Hiring Assistant. Send earlier messages in `history`."""
    return await service.chat(data, user)
