from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.llm.base import LLMClient
from app.integrations.llm.factory import get_llm_client
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.dependencies import get_notification_service
from app.modules.notifications.services import NotificationService
from app.modules.screening.repositories import ScreeningRepository
from app.modules.screening.services import ScreeningService


def get_screening_repository(session: SessionDep) -> ScreeningRepository:
    return ScreeningRepository(session)


def get_screening_service(
    screening: Annotated[ScreeningRepository, Depends(get_screening_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
    llm: Annotated[LLMClient, Depends(get_llm_client)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> ScreeningService:
    return ScreeningService(screening, jobs, llm, notifications)


ScreeningServiceDep = Annotated[ScreeningService, Depends(get_screening_service)]
