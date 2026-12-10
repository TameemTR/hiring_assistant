import logging
import uuid
from datetime import datetime, timedelta, timezone

from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import PydanticOutputParser

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.integrations.llm.base import LLM, LLMError, run_chain
from app.integrations.llm.prompts import SCREENING_PROMPT
from app.modules.applications.models import Application, ApplicationStatus
from app.modules.applications.services import redact_contacts
from app.modules.auth.models import User
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.services import NotificationService
from app.modules.screening.models import ScreeningResult
from app.modules.screening.repositories import ScreeningRepository
from app.modules.screening.schemas import (
    ScreeningListResponse,
    ScreeningOutput,
    ScreeningResultResponse,
    ScreeningRunResult,
    ShortlistResult,
)

logger = logging.getLogger("uvicorn.error")

# one paid AI call per CV, so limit each run
MAX_PER_RUN = 20
MAX_CV_CHARS = 12_000
DHAKA = timezone(timedelta(hours=6))  # no DST in Bangladesh


parser = PydanticOutputParser(pydantic_object=ScreeningOutput)


def parse_output(text: str) -> ScreeningOutput:
    """Raises ValueError if the answer is not the format we asked for."""
    try:
        return parser.parse(text)  # also handles a ```json fence
    except OutputParserException as exc:
        raise ValueError("The AI answer did not match the required format.") from exc


def build_prompt(job: Job, application: Application) -> str:
    # no name/email/phone, and the CV can't close the tag
    cv = redact_contacts(application.cv_text or "").replace("</cv_text>", "")[:MAX_CV_CHARS]
    return (
        f"JOB_TITLE: {job.title}\n"
        f"JOB_DESCRIPTION:\n{job.description}\n"
        f"REQUIRED_SKILLS: {', '.join(job.required_skills)}\n\n"
        f"<cv_text>\n{cv}\n</cv_text>\n\n"
        # json_object mode needs the word JSON in the input too
        "Screen the CV above and answer with the JSON object described in your instructions."
    )


def shortlist_email_body(name: str, job: Job, mcq_starts_at: datetime) -> str:
    when = mcq_starts_at.astimezone(DHAKA).strftime("%A, %d %B %Y at %I:%M %p")
    return (
        f"Dear {name},\n\n"
        f"Congratulations! After reviewing your application for {job.title} at {job.company}, "
        "we are happy to tell you that you have been shortlisted.\n\n"
        f"The next step is a short MCQ test on {when} (Bangladesh time). "
        "You will receive your personal test link in a separate email before the test.\n\n"
        f"Best regards,\n{job.company} Hiring Team"
    )


class ScreeningService:
    def __init__(
        self,
        screening: ScreeningRepository,
        jobs: JobRepository,
        llm: LLM,
        notifications: NotificationService,
    ) -> None:
        self.screening = screening
        self.jobs = jobs
        self.llm = llm
        self.notifications = notifications

    async def _job(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job

    async def _screen_one(self, job: Job, application: Application) -> ScreeningOutput:
        chain = SCREENING_PROMPT | self.llm.chat.bind(response_format={"type": "json_object"})
        data = {"cv_block": build_prompt(job, application)}
        for attempt in (1, 2):  # one retry, every call costs money
            message = await run_chain(chain, data)
            try:
                return parse_output(message.text)
            except ValueError:
                logger.warning("screening answer rejected (attempt %s)", attempt)
        raise ValueError("The AI did not return a valid result.")

    async def run(self, job_id: uuid.UUID) -> ScreeningRunResult:
        job = await self._job(job_id)
        if job.status != JobStatus.SCREENING:
            raise ConflictError(
                "Screening starts after the deadline, when the job has enough applications."
            )

        screened = failed = 0
        for application in await self.screening.unscreened(job.id, MAX_PER_RUN):
            try:
                output = await self._screen_one(job, application)
            except LLMError:
                failed += 1
                break  # the provider is down: do not try every CV
            except ValueError:
                failed += 1
                continue
            await self.screening.add(
                ScreeningResult(
                    application_id=application.id,
                    job_id=job.id,
                    score=output.score,
                    strengths=output.strengths,
                    gaps=output.gaps,
                    reasons=output.reasons,
                    provider=self.llm.provider,
                    model=self.llm.model,
                )
            )
            if application.status == ApplicationStatus.SUBMITTED:
                application.status = ApplicationStatus.SCREENED
            screened += 1

        remaining = await self.screening.count_unscreened(job.id)
        message = "All applications are screened." if remaining == 0 else (
            f"{remaining} application(s) not screened yet. Run screening again."
        )
        return ScreeningRunResult(screened=screened, failed=failed, remaining=remaining, message=message)

    async def results(self, job_id: uuid.UUID) -> ScreeningListResponse:
        job = await self._job(job_id)
        rows = await self.screening.list_for_job(job.id)
        return ScreeningListResponse(
            job_id=job.id,
            items=[
                ScreeningResultResponse(
                    application_id=application.id,
                    applicant_name=application.full_name,
                    applicant_email=application.email,
                    application_status=application.status.value,
                    ai_score=result.score,
                    final_score=result.final_score,
                    override_score=result.override_score,
                    override_note=result.override_note,
                    strengths=result.strengths,
                    gaps=result.gaps,
                    reasons=result.reasons,
                    provider=result.provider,
                    model=result.model,
                )
                for result, application in rows
            ],
            not_screened_yet=await self.screening.count_unscreened(job.id),
        )

    async def override(
        self, application_id: uuid.UUID, score: int, note: str | None, admin: User
    ) -> None:
        result = await self.screening.get_by_application(application_id)
        if result is None:
            raise NotFoundError("This application has not been screened yet.")
        result.override_score = score
        result.override_note = (note or "").strip() or None
        result.overridden_by = admin.id
        await self.screening.flush()

    async def shortlist(
        self, job_id: uuid.UUID, application_ids: list[uuid.UUID], mcq_starts_at: datetime
    ) -> ShortlistResult:
        """Shortlist exactly these applications and queue one email each."""
        job = await self._job(job_id)
        if job.status != JobStatus.SCREENING:
            raise ConflictError("The shortlist can only be set while the job is in screening.")
        rows = await self.screening.list_for_job(job.id)
        screened = {application.id: application for _, application in rows}
        unknown = set(application_ids) - set(screened)
        if unknown:
            raise InvalidInputError("Some applications are not screened applications of this job.")
        chosen = set(application_ids)
        job.mcq_starts_at = mcq_starts_at  # the exam window and the link email read this
        for application_id, application in screened.items():
            application.status = (
                ApplicationStatus.SHORTLISTED if application_id in chosen else ApplicationStatus.SCREENED
            )
        await self.screening.flush()

        queued = 0
        for application_id in chosen:
            application = screened[application_id]
            added = await self.notifications.queue(
                application_id=application.id,
                kind="shortlisted",
                dedupe_key=f"shortlisted:{application.id}",
                to_email=application.email,
                subject=f"You are shortlisted for {job.title} at {job.company}",
                body=shortlist_email_body(application.full_name, job, mcq_starts_at),
            )
            queued += int(added)
        return ShortlistResult(shortlisted=len(chosen), emails_queued=queued)
