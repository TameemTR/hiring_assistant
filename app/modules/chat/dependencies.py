from typing import Annotated

from fastapi import Depends

from app.integrations.llm.base import LLM
from app.integrations.llm.factory import get_llm
from app.modules.applications.dependencies import ApplicationServiceDep
from app.modules.chat.services import ChatService
from app.modules.knowledge.dependencies import KnowledgeServiceDep


def get_chat_service(
    llm: Annotated[LLM, Depends(get_llm)],
    applications: ApplicationServiceDep,
    knowledge: KnowledgeServiceDep,
) -> ChatService:
    return ChatService(llm, applications, knowledge)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
