import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.modules.auth.models import User
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.schemas import DueJobResult, JobCreate, JobUpdate

MAX_TOTAL_DEADLINE_DAYS = 180


class JobService:
    def __init__(self, jobs: JobRepository) -> None:
        self.jobs = jobs

    async def create(self, data: JobCreate, admin: User) -> Job:
        if await self.jobs.get_by_company_title(data.company, data.title):
            raise ConflictError("This company already has a job with this title.")
        job = Job(**data.model_dump(), status=JobStatus.DRAFT, created_by=admin.id)
        return await self.jobs.add(job)

    async def get(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job

    async def list(
        self,
        *,
        title: str | None,
        status: JobStatus | None,
        company: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Job], int]:
        return await self.jobs.list(
            title=title, status=status, company=company, limit=limit, offset=offset
        )

    async def update(self, job_id: uuid.UUID, data: JobUpdate) -> Job:
        job = await self.get(job_id)
        changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}

        new_company = changes.get("company", job.company)
        new_title = changes.get("title", job.title)
        if (new_company, new_title) != (job.company, job.title):
            other = await self.jobs.get_by_company_title(new_company, new_title)
            if other and other.id != job.id:
                raise ConflictError("This company already has a job with this title.")

        # Publishing again after "awaiting decision" (a repost) starts a new application window.
        reposting = job.status == JobStatus.AWAITING_DECISION
        if changes.get("status") == JobStatus.PUBLISHED and (job.published_at is None or reposting):
            job.published_at = datetime.now(UTC)
        for field, value in changes.items():
            setattr(job, field, value)
        return await self.jobs.save(job)

    async def delete(self, job_id: uuid.UUID) -> None:
        job = await self.get(job_id)
        await self.jobs.delete(job)

    async def extend(self, job_id: uuid.UUID, extra_days: int) -> Job:
        """Give applicants more time and reopen the job.

        The new deadline is extra_days after the later of the old deadline and now.
        """
        job = await self.get(job_id)
        if job.status not in (JobStatus.PUBLISHED, JobStatus.AWAITING_DECISION):
            raise ConflictError("Only a published job can be extended.")
        if datetime.now(UTC) > job.deadline_at:
            # The deadline is already over: the new window starts today.
            job.published_at = datetime.now(UTC)
            job.deadline_days = extra_days
        else:
            if job.deadline_days + extra_days > MAX_TOTAL_DEADLINE_DAYS:
                raise InvalidInputError(
                    f"The deadline cannot be longer than {MAX_TOTAL_DEADLINE_DAYS} days in total."
                )
            job.deadline_days += extra_days
        job.status = JobStatus.PUBLISHED
        return await self.jobs.save(job)

    async def process_deadlines(self, now: datetime | None = None) -> Sequence[DueJobResult]:  # not list[...]: this class has a method named list
        """Decide what happens to every published job whose deadline has passed.

        Enough applications: screening starts. Too few: the admin decides (extend or repost).
        Safe to run twice: a job that was handled is no longer "published".
        """
        now = now or datetime.now(UTC)
        results = []
        for job in await self.jobs.lock_published():
            if now <= job.deadline_at:
                continue
            count = await self.jobs.count_applications(job.id)
            job.status = (
                JobStatus.SCREENING if count >= job.min_applications else JobStatus.AWAITING_DECISION
            )
            await self.jobs.save(job)
            results.append(
                DueJobResult(
                    job_id=job.id,
                    title=job.title,
                    applications=count,
                    min_applications=job.min_applications,
                    new_status=job.status,
                )
            )
        return results
