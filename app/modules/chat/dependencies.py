from typing import Annotated

from fastapi import Depends

from app.integrations.llm.base import LLMClient
from app.integrations.llm.factory import get_llm_client
from app.modules.applications.dependencies import ApplicationServiceDep
from app.modules.chat.services import ChatService
from app.modules.knowledge.dependencies import KnowledgeServiceDep


def get_chat_service(
    llm: Annotated[LLMClient, Depends(get_llm_client)],
    applications: ApplicationServiceDep,
    knowledge: KnowledgeServiceDep,
) -> ChatService:
    return ChatService(llm, applications, knowledge)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
