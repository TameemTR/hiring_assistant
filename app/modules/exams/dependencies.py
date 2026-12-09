from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.exams.repositories import ExamRepository
from app.modules.exams.services import ExamService
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository


def get_exam_repository(session: SessionDep) -> ExamRepository:
    return ExamRepository(session)


def get_exam_service(
    exams: Annotated[ExamRepository, Depends(get_exam_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
) -> ExamService:
    return ExamService(exams, jobs)


ExamServiceDep = Annotated[ExamService, Depends(get_exam_service)]
