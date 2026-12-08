from typing import Annotated

from fastapi import Depends

from app.integrations.llm.base import LLMClient
from app.integrations.llm.factory import get_llm_client
from app.modules.chat.services import ChatService


def get_chat_service(
    llm: Annotated[LLMClient, Depends(get_llm_client)],
) -> ChatService:
    return ChatService(llm)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
