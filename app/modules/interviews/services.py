import logging
import uuid
from datetime import UTC, datetime, timedelta

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.core.security import hash_link_token, new_link_token
from app.integrations.calendar.base import CalendarClient, CalendarError
from app.integrations.calendar.slots import DHAKA, find_free_slot
from app.modules.applications.models import Application, ApplicationStatus
from app.core.config import get_settings
from app.modules.interviews.models import Interview, TermsAcceptance
from app.modules.interviews.repositories import InterviewRepository
from app.modules.interviews.schemas import (
    AcceptReceipt,
    AcceptTermsRequest,
    ApproveResult,
    FeedbackRequest,
    InterviewListResponse,
    InterviewResponse,
    PublicTermsInfo,
)
from app.modules.interviews.terms import (
    TERMS_TEXT,
    TERMS_VALID_DAYS,
    not_selected_body,
    selected_body,
)
from app.modules.jobs.models import Job
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.services import NotificationService

DEFAULT_LEAD = timedelta(hours=24)  # the first interview is at least this far away unless the admin says otherwise
SEARCH_WINDOW = timedelta(days=31)
LINK_LEAD = timedelta(hours=12)  # the Meet link goes out this long before the interview

logger = logging.getLogger("uvicorn.error")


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


def meet_link_body_applicant(name: str, job: Job, interview: Interview) -> str:
    return (
        f"Dear {name},\n\n"
        f"Your online interview for {job.title} at {job.company} is coming up.\n\n"
        f"When: {when_text(interview.scheduled_at)} (Bangladesh time).\n"
        f"Google Meet link: {interview.meet_link}\n\n"
        "Please join a few minutes early and keep your CV and a working microphone and camera ready. "
        "Please do not share this link with anyone else.\n\n"
        f"Best regards,\n{job.company} Hiring Team"
    )


def meet_link_body_hr(application: Application, job: Job, interview: Interview) -> str:
    return (
        f"Interview reminder for {job.title} at {job.company}.\n\n"
        f"Applicant: {application.full_name}\n"
        f"When: {when_text(interview.scheduled_at)} (Bangladesh time).\n"
        f"Google Meet link: {interview.meet_link}\n\n"
        "After the interview, please record your feedback and recommendation in the app."
    )


def terms_state(terms: TermsAcceptance, now: datetime) -> str:
    if terms.accepted_at is not None:
        return "accepted"
    return "expired" if terms.expires_at <= now else "pending"


def to_response(
    interview: Interview, application: Application, terms: TermsAcceptance | None = None
) -> InterviewResponse:
    return InterviewResponse(
        terms_status=terms_state(terms, datetime.now(UTC)) if terms else None,
        terms_accepted_at=terms.accepted_at if terms else None,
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
        terms = await self.interviews.terms_for([a.id for _, a in rows])
        return InterviewListResponse(job_id=job.id, items=[to_response(i, a, terms.get(a.id)) for i, a in rows])

    async def _locked(self, interview_id: uuid.UUID) -> tuple[Interview, Application]:
        row = await self.interviews.get_for_update(interview_id)
        if row is None:
            raise NotFoundError("Interview not found.")
        return row

    async def add_feedback(
        self, interview_id: uuid.UUID, user_id: uuid.UUID, data: FeedbackRequest
    ) -> InterviewResponse:
        """The interviewer (recruiter or admin) records notes, a 1-5 rating and a recommendation.
        Only after the interview has started, and until the admin has decided. Saving again replaces it."""
        interview, application = await self._locked(interview_id)
        if interview.decision is not None:
            raise ConflictError("The final decision has been made, so the feedback can no longer change.")
        now = datetime.now(UTC)
        if interview.scheduled_at > now:
            raise ConflictError("The interview has not started yet.")
        interview.feedback = data.feedback
        interview.rating = data.rating
        interview.recommendation = data.recommendation
        interview.feedback_by = user_id
        interview.feedback_at = now
        return to_response(interview, application)

    async def decide(self, interview_id: uuid.UUID, user_id: uuid.UUID, decision: str) -> InterviewResponse:
        """The admin confirms: selected or not selected. Needs the interviewer's feedback first, and is final.
        In the same transaction: selected gets a congratulations email with a personal terms link (7 days),
        not selected gets a thank-you email."""
        interview, application = await self._locked(interview_id)
        if interview.decision is not None:
            raise ConflictError("The final decision for this applicant has already been made.")
        if interview.feedback_at is None:
            raise ConflictError("Record the interviewer's feedback before the final decision.")
        interview.decision = decision
        interview.decided_by = user_id
        interview.decided_at = datetime.now(UTC)
        job = await self._job(interview.job_id)
        terms = None
        if decision == "selected":
            application.status = ApplicationStatus.SELECTED
            token = new_link_token()
            terms = await self.interviews.add_terms(
                TermsAcceptance(
                    application_id=application.id,
                    token_hash=hash_link_token(token),
                    expires_at=interview.decided_at + timedelta(days=TERMS_VALID_DAYS),
                )
            )
            link = f"{get_settings().PUBLIC_BASE_URL.rstrip('/')}/ui/terms.html?token={token}"
            await self.notifications.queue(
                application_id=application.id,
                kind="interview_selected",
                dedupe_key=f"interview_selected:{application.id}",
                to_email=application.email,
                subject=f"Congratulations! You are selected for {job.title} at {job.company}",
                body=selected_body(application.full_name, job.title, job.company, link, when_text(terms.expires_at)),
            )
        else:
            application.status = ApplicationStatus.NOT_SELECTED
            await self.notifications.queue(
                application_id=application.id,
                kind="interview_not_selected",
                dedupe_key=f"interview_not_selected:{application.id}",
                to_email=application.email,
                subject=f"Your application for {job.title} at {job.company}",
                body=not_selected_body(application.full_name, job.title, job.company),
            )
        return to_response(interview, application, terms)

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


class InterviewLinkService:
    """12 hours before an interview: invite the guests to the calendar event (which is when the Meet link
    becomes visible to them) and email the link to the applicant and to HR."""

    def __init__(
        self, interviews: InterviewRepository, calendar: CalendarClient, notifications: NotificationService
    ) -> None:
        self.interviews = interviews
        self.calendar = calendar
        self.notifications = notifications

    async def send_links(self, now: datetime | None = None) -> int:
        """Safe to run twice: an interview whose link_sent_at is set is never picked again, rows are locked,
        and both emails have dedupe keys. An interview less than 12 hours away is handled at once.
        If the calendar fails, the interview is left alone and the next run tries again."""
        now = now or datetime.now(UTC)
        hr_email = get_settings().HR_EMAIL
        done = 0
        for interview, application, job in await self.interviews.due_for_link(now, now + LINK_LEAD):
            try:
                await self.calendar.add_guests(interview.calendar_event_id, [application.email, hr_email])
            except CalendarError:
                logger.exception("could not invite guests for interview %s", interview.id)
                continue
            await self.notifications.queue(
                application_id=application.id,
                kind="interview_link",
                dedupe_key=f"interview_link:{application.id}",
                to_email=application.email,
                subject=f"Your interview link for {job.title} at {job.company}",
                body=meet_link_body_applicant(application.full_name, job, interview),
            )
            await self.notifications.queue(
                application_id=application.id,
                kind="interview_link_hr",
                dedupe_key=f"interview_link_hr:{interview.id}",
                to_email=hr_email,
                subject=f"Interview with {application.full_name} for {job.title}",
                body=meet_link_body_hr(application, job, interview),
            )
            interview.link_sent_at = now
            done += 1
        return done


TERMS_MESSAGES = {
    "pending": "Please read the terms and conditions below, type your full name and tick the box to accept.",
    "accepted": "You have accepted the terms and conditions. Thank you.",
    "expired": "This link has expired. Please contact the hiring team.",
}


class TermsService:
    """The public terms and conditions form. The personal link is the key; no login."""

    def __init__(self, interviews: InterviewRepository) -> None:
        self.interviews = interviews

    async def _context(self, token: str, *, lock: bool = False):
        row = await self.interviews.terms_context(hash_link_token(token), lock=lock) if len(token) <= 200 else None
        if row is None:
            # The same answer for a wrong token and an old one: nothing to learn by guessing.
            raise NotFoundError("This link is not valid.")
        return row

    async def info(self, token: str, now: datetime | None = None) -> PublicTermsInfo:
        terms, application, job = await self._context(token)
        state = terms_state(terms, now or datetime.now(UTC))
        return PublicTermsInfo(
            state=state,
            message=TERMS_MESSAGES[state],
            applicant_name=application.full_name,
            job_title=job.title,
            company=job.company,
            terms_text=TERMS_TEXT,
            expires_at=terms.expires_at,
            accepted_at=terms.accepted_at,
        )

    async def accept(self, token: str, data: AcceptTermsRequest, now: datetime | None = None) -> AcceptReceipt:
        """One acceptance only; the answer is saved with the time and the typed name."""
        now = now or datetime.now(UTC)
        terms, _application, _job = await self._context(token, lock=True)
        state = terms_state(terms, now)
        if state == "accepted":
            raise ConflictError("You have already accepted the terms and conditions.")
        if state == "expired":
            raise ConflictError(TERMS_MESSAGES["expired"])
        terms.accepted_at = now
        terms.signed_name = data.full_name
        return AcceptReceipt(accepted_at=now, message=TERMS_MESSAGES["accepted"])
