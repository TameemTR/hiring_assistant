import asyncio
import re
import uuid
from datetime import UTC, datetime, timedelta

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.modules.applications.cv import (
    clean_filename,
    extract_cv_text,
    validate_pdf_bytes,
)
from app.modules.applications.models import Application, ApplicationStatus
from app.modules.applications.repositories import ApplicationRepository
from app.modules.applications.schemas import (
    ApplicationSearchResult,
    ApplicationSummary,
    EvaluationData,
    JobPipelineStats,
)
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository

CV_EXCERPT_CHARS = 300

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"\+?\d[\d ()-]{7,}\d")


def redact_contacts(text: str) -> str:
    """Remove emails and phone numbers before CV text leaves the backend."""
    text = EMAIL_PATTERN.sub("[email removed]", text)
    # 9+ digits, so that year ranges like "2019 - 2023" stay.
    return PHONE_PATTERN.sub(
        lambda m: "[phone removed]" if sum(c.isdigit() for c in m[0]) >= 9 else m[0],
        text,
    )


class ApplicationService:
    def __init__(self, applications: ApplicationRepository) -> None:
        self.applications = applications

    async def search(
        self,
        *,
        job_title: str | None = None,
        status: ApplicationStatus | None = None,
        keyword: str | None = None,
        limit: int = 10,
    ) -> ApplicationSearchResult:
        rows, total = await self.applications.search(
            job_title=job_title, status=status, keyword=keyword, limit=limit
        )
        return ApplicationSearchResult(
            total=total,
            applications=[
                ApplicationSummary(
                    application_id=application.id,
                    applicant_name=application.full_name,
                    job_title=job.title,
                    company=job.company,
                    status=application.status.value,
                    cv_excerpt=redact_contacts(application.cv_text or "")[:CV_EXCERPT_CHARS],
                )
                for application, job in rows
            ],
        )

    async def pipeline_stats(
        self, *, job_title: str | None = None
    ) -> list[JobPipelineStats]:
        rows = await self.applications.count_by_job_and_status(job_title=job_title)
        stats: dict = {}
        for job, status, count in rows:
            item = stats.setdefault(
                job.id,
                JobPipelineStats(
                    job_id=job.id,
                    title=job.title,
                    company=job.company,
                    job_status=job.status.value,
                    min_applications=job.min_applications,
                    total_applications=0,
                    by_status={},
                ),
            )
            if status is not None:
                item.by_status[status.value] = count
                item.total_applications += count
        return list(stats.values())

    async def evaluation_data(self, application_id: uuid.UUID) -> EvaluationData:
        row = await self.applications.get_with_job(application_id)
        if row is None:
            raise NotFoundError("Application not found.")
        application, job = row
        cv_text = redact_contacts(application.cv_text or "(no CV text)")
        return EvaluationData(
            job_title=job.title,
            company=job.company,
            job_description=job.description,
            required_skills=job.required_skills,
            # the applicant must not be able to close the data block early
            cv_text=cv_text.replace("</cv_text>", ""),
        )


PHONE_ALLOWED = re.compile(r"^\+?[\d ()-]{7,30}$")


class ApplicationIntakeService:
    """Applicant side: public job page and application with a PDF CV."""

    def __init__(self, applications: ApplicationRepository, jobs: JobRepository) -> None:
        self.applications = applications
        self.jobs = jobs

    @staticmethod
    def deadline_of(job: Job) -> datetime:
        start = job.published_at or job.created_at
        return start + timedelta(days=job.deadline_days)

    async def get_open_job(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        # A draft does not exist for the public.
        if job is None or job.status == JobStatus.DRAFT:
            raise NotFoundError("Job not found.")
        if job.status != JobStatus.PUBLISHED or datetime.now(UTC) > self.deadline_of(job):
            raise ConflictError("This job is no longer accepting applications.")
        return job

    async def submit(
        self,
        job_id: uuid.UUID,
        *,
        full_name: str,
        email: str,
        phone: str | None,
        filename: str | None,
        data: bytes,
    ) -> tuple[Application, Job]:
        job = await self.get_open_job(job_id)
        validate_pdf_bytes(filename, data)

        email = email.strip().lower()
        phone = (phone or "").strip() or None
        if phone and not PHONE_ALLOWED.match(phone):
            raise InvalidInputError("The phone number is not valid.")
        if await self.applications.get_by_job_and_email(job.id, email):
            raise ConflictError("You have already applied for this job with this email.")

        text = await asyncio.to_thread(extract_cv_text, data)
        application = await self.applications.add(
            Application(
                job_id=job.id,
                full_name=full_name.strip(),
                email=email,
                phone=phone,
                cv_filename=clean_filename(filename),
                cv_text=text,
                cv_pdf=data,
            )
        )
        return application, job


class ApplicationStaffService:
    def __init__(self, applications: ApplicationRepository) -> None:
        self.applications = applications

    async def list(
        self,
        *,
        job_id: uuid.UUID | None,
        status: ApplicationStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Application], int]:
        return await self.applications.list_for_staff(
            job_id=job_id, status=status, limit=limit, offset=offset
        )

    async def get_cv(self, application_id: uuid.UUID) -> bytes:
        application = await self.applications.get_with_cv(application_id)
        if application is None:
            raise NotFoundError("Application not found.")
        if not application.cv_pdf:
            raise NotFoundError("No CV file is stored for this application.")
        return application.cv_pdf
