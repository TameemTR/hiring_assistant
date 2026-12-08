from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.services import JobService


def get_job_repository(session: SessionDep) -> JobRepository:
    return JobRepository(session)


def get_job_service(
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
) -> JobService:
    return JobService(jobs)


JobServiceDep = Annotated[JobService, Depends(get_job_service)]
