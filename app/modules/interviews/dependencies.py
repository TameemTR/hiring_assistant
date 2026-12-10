from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.calendar.base import CalendarClient
from app.integrations.calendar.factory import get_calendar_client
from app.modules.interviews.repositories import InterviewRepository
from app.modules.interviews.services import InterviewLinkService, InterviewService, TermsService
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.dependencies import get_notification_service
from app.modules.notifications.services import NotificationService


def get_interview_repository(session: SessionDep) -> InterviewRepository:
    return InterviewRepository(session)


def get_interview_service(
    interviews: Annotated[InterviewRepository, Depends(get_interview_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
    calendar: Annotated[CalendarClient, Depends(get_calendar_client)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> InterviewService:
    return InterviewService(interviews, jobs, calendar, notifications)


InterviewServiceDep = Annotated[InterviewService, Depends(get_interview_service)]


def get_interview_link_service(
    interviews: Annotated[InterviewRepository, Depends(get_interview_repository)],
    calendar: Annotated[CalendarClient, Depends(get_calendar_client)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> InterviewLinkService:
    return InterviewLinkService(interviews, calendar, notifications)


InterviewLinkServiceDep = Annotated[InterviewLinkService, Depends(get_interview_link_service)]


def get_terms_service(
    interviews: Annotated[InterviewRepository, Depends(get_interview_repository)],
) -> TermsService:
    return TermsService(interviews)


TermsServiceDep = Annotated[TermsService, Depends(get_terms_service)]
