from typing import Annotated

from fastapi import Depends

from app.modules.knowledge.dependencies import KnowledgeServiceDep
from app.modules.policies.services import PolicyService


def get_policy_service(knowledge: KnowledgeServiceDep) -> PolicyService:
    return PolicyService(knowledge)


PolicyServiceDep = Annotated[PolicyService, Depends(get_policy_service)]
