import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.posts.models import JobPost


class JobPostRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_job(self, job_id: uuid.UUID) -> JobPost | None:
        result = await self.session.execute(select(JobPost).where(JobPost.job_id == job_id))
        return result.scalar_one_or_none()

    async def get_by_job_for_update(self, job_id: uuid.UUID) -> JobPost | None:
        """Locked, so two clicks on "post" at the same moment cannot post twice."""
        result = await self.session.execute(
            select(JobPost).where(JobPost.job_id == job_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def add(self, post: JobPost) -> JobPost:
        self.session.add(post)
        await self.session.flush()
        await self.session.refresh(post)
        return post

    async def save(self, post: JobPost) -> JobPost:
        await self.session.flush()
        await self.session.refresh(post)
        return post
