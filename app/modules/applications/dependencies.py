from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.applications.repositories import ApplicationRepository
from app.modules.applications.services import ApplicationService


def get_application_repository(session: SessionDep) -> ApplicationRepository:
    return ApplicationRepository(session)


def get_application_service(
    applications: Annotated[ApplicationRepository, Depends(get_application_repository)],
) -> ApplicationService:
    return ApplicationService(applications)


ApplicationServiceDep = Annotated[ApplicationService, Depends(get_application_service)]
