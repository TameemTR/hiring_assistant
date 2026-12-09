from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.exams.repositories import ExamRepository
from app.modules.exams.services import ExamLinkService, ExamService, ExamTakingService
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.dependencies import get_notification_service
from app.modules.notifications.services import NotificationService


def get_exam_repository(session: SessionDep) -> ExamRepository:
    return ExamRepository(session)


def get_exam_service(
    exams: Annotated[ExamRepository, Depends(get_exam_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
) -> ExamService:
    return ExamService(exams, jobs)


ExamServiceDep = Annotated[ExamService, Depends(get_exam_service)]


def get_exam_link_service(
    exams: Annotated[ExamRepository, Depends(get_exam_repository)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> ExamLinkService:
    return ExamLinkService(exams, notifications)


ExamLinkServiceDep = Annotated[ExamLinkService, Depends(get_exam_link_service)]


def get_exam_taking_service(
    exams: Annotated[ExamRepository, Depends(get_exam_repository)],
) -> ExamTakingService:
    return ExamTakingService(exams)


ExamTakingServiceDep = Annotated[ExamTakingService, Depends(get_exam_taking_service)]
