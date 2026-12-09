import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.modules.applications.models import Application, ApplicationStatus
from app.modules.jobs.models import Job


class ApplicationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(
        self,
        *,
        job_title: str | None,
        status: ApplicationStatus | None,
        keyword: str | None,
        limit: int,
    ) -> tuple[list[tuple[Application, Job]], int]:
        query = select(Application, Job).join(Job, Application.job_id == Job.id)
        if job_title:
            query = query.where(Job.title.ilike(f"%{job_title}%"))
        if status:
            query = query.where(Application.status == status)
        if keyword:
            pattern = f"%{keyword}%"
            query = query.where(
                or_(
                    Application.full_name.ilike(pattern),
                    Application.cv_text.ilike(pattern),
                )
            )

        total = await self.session.scalar(
            select(func.count()).select_from(query.subquery())
        )
        result = await self.session.execute(
            query.order_by(Application.created_at.desc(), Application.id).limit(limit)
        )
        return [(application, job) for application, job in result.all()], total or 0

    async def count_by_job_and_status(
        self, *, job_title: str | None
    ) -> list[tuple[Job, ApplicationStatus | None, int]]:
        # Outer join: a job with no applications must still appear, with 0.
        query = (
            select(Job, Application.status, func.count(Application.id))
            .outerjoin(Application, Application.job_id == Job.id)
            .group_by(Job.id, Application.status)
            .order_by(Job.title, Job.id)
        )
        if job_title:
            query = query.where(Job.title.ilike(f"%{job_title}%"))
        result = await self.session.execute(query)
        return [(job, status, count) for job, status, count in result.all()]

    async def get_with_job(
        self, application_id: uuid.UUID
    ) -> tuple[Application, Job] | None:
        result = await self.session.execute(
            select(Application, Job)
            .join(Job, Application.job_id == Job.id)
            .where(Application.id == application_id)
        )
        row = result.first()
        return (row[0], row[1]) if row else None

    async def get_by_job_and_email(
        self, job_id: uuid.UUID, email: str
    ) -> Application | None:
        result = await self.session.execute(
            select(Application).where(
                Application.job_id == job_id, Application.email == email
            )
        )
        return result.scalar_one_or_none()

    async def add(self, application: Application) -> Application:
        self.session.add(application)
        await self.session.flush()
        await self.session.refresh(application)
        return application

    async def list_for_staff(
        self,
        *,
        job_id: uuid.UUID | None,
        status: ApplicationStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Application], int]:
        query = select(Application)
        if job_id:
            query = query.where(Application.job_id == job_id)
        if status:
            query = query.where(Application.status == status)
        total = await self.session.scalar(
            select(func.count()).select_from(query.subquery())
        )
        result = await self.session.execute(
            query.order_by(Application.created_at.desc(), Application.id)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all()), total or 0

    async def get_with_cv(self, application_id: uuid.UUID) -> Application | None:
        # undefer: this is the one place that really needs the PDF bytes.
        result = await self.session.execute(
            select(Application)
            .options(undefer(Application.cv_pdf))
            .where(Application.id == application_id)
        )
        return result.scalar_one_or_none()
