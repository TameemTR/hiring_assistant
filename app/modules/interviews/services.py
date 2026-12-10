import uuid
from datetime import UTC, datetime, timedelta

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.integrations.calendar.base import CalendarClient
from app.integrations.calendar.slots import DHAKA, find_free_slot
from app.modules.applications.models import Application, ApplicationStatus
from app.core.config import get_settings
from app.modules.interviews.models import Interview
from app.modules.interviews.repositories import InterviewRepository
from app.modules.interviews.schemas import (
    ApproveResult,
    InterviewListResponse,
    InterviewResponse,
)
from app.modules.jobs.models import Job
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.services import NotificationService

DEFAULT_LEAD = timedelta(hours=24)  # the first interview is at least this far away unless the admin says otherwise
SEARCH_WINDOW = timedelta(days=31)


def when_text(value: datetime) -> str:
    return value.astimezone(DHAKA).strftime("%A, %d %B %Y at %I:%M %p")


def interview_scheduled_body(name: str, job: Job, interview: Interview) -> str:
    minutes = int((interview.ends_at - interview.scheduled_at).total_seconds() // 60)
    return (
        f"Dear {name},\n\n"
        f"Congratulations on passing the MCQ test for {job.title} at {job.company}! "
        "We would like to invite you to an online interview.\n\n"
        f"When: {when_text(interview.scheduled_at)} (Bangladesh time), about {minutes} minutes.\n\n"
        "You will receive the Google Meet link by email 12 hours before the interview. "
        "If this time does not work for you, please reply to this email as soon as you can.\n\n"
        f"Best regards,\n{job.company} Hiring Team"
    )


def to_response(interview: Interview, application: Application) -> InterviewResponse:
    return InterviewResponse(
        interview_id=interview.id,
        application_id=application.id,
        applicant_name=application.full_name,
        applicant_email=application.email,
        scheduled_at=interview.scheduled_at,
        ends_at=interview.ends_at,
        meet_link=interview.meet_link,
        provider=interview.provider,
        link_sent_at=interview.link_sent_at,
        feedback=interview.feedback,
        rating=interview.rating,
        recommendation=interview.recommendation,
        feedback_at=interview.feedback_at,
        decision=interview.decision,
        decided_at=interview.decided_at,
    )


class InterviewService:
    def __init__(
        self,
        interviews: InterviewRepository,
        jobs: JobRepository,
        calendar: CalendarClient,
        notifications: NotificationService,
    ) -> None:
        self.interviews = interviews
        self.jobs = jobs
        self.calendar = calendar
        self.notifications = notifications

    async def _job(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job

    async def list_interviews(self, job_id: uuid.UUID) -> InterviewListResponse:
        job = await self._job(job_id)
        rows = await self.interviews.list_for_job(job.id)
        return InterviewListResponse(job_id=job.id, items=[to_response(i, a) for i, a in rows])

    async def approve(
        self, job_id: uuid.UUID, application_ids: list[uuid.UUID], not_before: datetime | None
    ) -> ApproveResult:
        """The admin approves applicants who passed the MCQ. Each gets a free slot, a calendar event
        (no guests yet) and one email with the date. Approving the same person twice does nothing."""
        job = await self._job(job_id)
        passed = {a.id: a for a in await self.interviews.passed_applications(job.id)}
        chosen = list(dict.fromkeys(application_ids))
        if set(chosen) - set(passed):
            raise InvalidInputError("Only applicants of this job who passed the MCQ can be approved for an interview.")
        already = await self.interviews.existing_for(chosen)

        now = datetime.now(UTC)
        earliest = max(not_before or now + DEFAULT_LEAD, now)
        minutes = get_settings().INTERVIEW_MINUTES
        scheduled = queued = 0
        # Best MCQ score first, so the best applicants get the earliest slots.
        for application in [passed[i] for i in passed if i in chosen and i not in already]:
            busy = await self.calendar.busy_slots(earliest, earliest + SEARCH_WINDOW)
            busy += await self.interviews.busy_slots(earliest)
            slot = find_free_slot(earliest, busy, minutes)
            if slot is None:
                raise ConflictError("No free interview slot was found in the next month.")
            start, end = slot
            event = await self.calendar.create_event(
                title=f"Interview: {application.full_name} - {job.title}",
                start=start,
                end=end,
                description=f"Interview for {job.title} at {job.company}.",
            )
            interview = await self.interviews.add(
                Interview(
                    application_id=application.id,
                    job_id=job.id,
                    scheduled_at=start,
                    ends_at=end,
                    provider=self.calendar.provider,
                    calendar_event_id=event.event_id,
                    meet_link=event.meet_link,
                )
            )
            application.status = ApplicationStatus.INTERVIEW_SCHEDULED
            added = await self.notifications.queue(
                application_id=application.id,
                kind="interview_scheduled",
                dedupe_key=f"interview_scheduled:{application.id}",
                to_email=application.email,
                subject=f"Interview invitation for {job.title} at {job.company}",
                body=interview_scheduled_body(application.full_name, job, interview),
            )
            queued += int(added)
            scheduled += 1

        listing = await self.list_interviews(job.id)
        return ApproveResult(
            scheduled=scheduled,
            already_scheduled=len(already),
            emails_queued=queued,
            items=[i for i in listing.items if i.application_id in set(chosen)],
        )
