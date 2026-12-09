from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.applications.repositories import ApplicationRepository
from app.modules.applications.services import (
    ApplicationIntakeService,
    ApplicationService,
    ApplicationStaffService,
)
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository


def get_application_repository(session: SessionDep) -> ApplicationRepository:
    return ApplicationRepository(session)


def get_application_service(
    applications: Annotated[ApplicationRepository, Depends(get_application_repository)],
) -> ApplicationService:
    return ApplicationService(applications)


def get_intake_service(
    applications: Annotated[ApplicationRepository, Depends(get_application_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
) -> ApplicationIntakeService:
    return ApplicationIntakeService(applications, jobs)


def get_staff_service(
    applications: Annotated[ApplicationRepository, Depends(get_application_repository)],
) -> ApplicationStaffService:
    return ApplicationStaffService(applications)


ApplicationServiceDep = Annotated[ApplicationService, Depends(get_application_service)]
IntakeServiceDep = Annotated[ApplicationIntakeService, Depends(get_intake_service)]
StaffServiceDep = Annotated[ApplicationStaffService, Depends(get_staff_service)]
