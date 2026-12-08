import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.models import User
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.schemas import JobCreate, JobUpdate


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

        if changes.get("status") == JobStatus.PUBLISHED and job.published_at is None:
            job.published_at = datetime.now(UTC)
        for field, value in changes.items():
            setattr(job, field, value)
        return await self.jobs.save(job)

    async def delete(self, job_id: uuid.UUID) -> None:
        job = await self.get(job_id)
        await self.jobs.delete(job)
