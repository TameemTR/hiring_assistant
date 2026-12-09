import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.applications.models import Application
from app.modules.jobs.models import Job, JobStatus


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, job_id: uuid.UUID) -> Job | None:
        return await self.session.get(Job, job_id)

    async def get_by_company_title(self, company: str, title: str) -> Job | None:
        result = await self.session.execute(
            select(Job).where(Job.company == company, Job.title == title)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        *,
        title: str | None,
        status: JobStatus | None,
        company: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Job], int]:
        query = select(Job)
        if title:
            query = query.where(Job.title.ilike(f"%{title}%"))
        if company:
            query = query.where(Job.company.ilike(f"%{company}%"))
        if status:
            query = query.where(Job.status == status)

        total = await self.session.scalar(
            select(func.count()).select_from(query.subquery())
        )
        result = await self.session.execute(
            query.order_by(Job.created_at.desc(), Job.id).limit(limit).offset(offset)
        )
        return list(result.scalars().all()), total or 0

    async def add(self, job: Job) -> Job:
        self.session.add(job)
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def save(self, job: Job) -> Job:
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def delete(self, job: Job) -> None:
        await self.session.delete(job)
        await self.session.flush()

    # Sequence, not list[...]: this class has a method named list.
    async def lock_published(self) -> Sequence[Job]:
        """Published jobs, locked so that two runs at the same time never handle the same job."""
        result = await self.session.execute(
            select(Job).where(Job.status == JobStatus.PUBLISHED).with_for_update(skip_locked=True)
        )
        return list(result.scalars().all())

    async def count_applications(self, job_id: uuid.UUID) -> int:
        return (
            await self.session.scalar(
                select(func.count()).select_from(Application).where(Application.job_id == job_id)
            )
        ) or 0
