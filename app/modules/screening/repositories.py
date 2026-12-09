import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.applications.models import Application
from app.modules.screening.models import ScreeningResult


class ScreeningRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _unscreened(self, job_id: uuid.UUID):
        has_result = select(ScreeningResult.id).where(
            ScreeningResult.application_id == Application.id
        )
        return select(Application).where(Application.job_id == job_id, ~has_result.exists())

    async def unscreened(self, job_id: uuid.UUID, limit: int) -> Sequence[Application]:
        result = await self.session.execute(
            self._unscreened(job_id).order_by(Application.created_at, Application.id).limit(limit)
        )
        return result.scalars().all()

    async def count_unscreened(self, job_id: uuid.UUID) -> int:
        return (
            await self.session.scalar(select(func.count()).select_from(self._unscreened(job_id).subquery()))
        ) or 0

    async def add(self, result: ScreeningResult) -> ScreeningResult:
        self.session.add(result)
        await self.session.flush()
        return result

    async def get_by_application(self, application_id: uuid.UUID) -> ScreeningResult | None:
        result = await self.session.execute(
            select(ScreeningResult).where(ScreeningResult.application_id == application_id)
        )
        return result.scalar_one_or_none()

    async def list_for_job(
        self, job_id: uuid.UUID
    ) -> Sequence[tuple[ScreeningResult, Application]]:
        final = func.coalesce(ScreeningResult.override_score, ScreeningResult.score)
        result = await self.session.execute(
            select(ScreeningResult, Application)
            .join(Application, Application.id == ScreeningResult.application_id)
            .where(ScreeningResult.job_id == job_id)
            .order_by(final.desc(), Application.created_at, Application.id)
        )
        return [(r, a) for r, a in result.all()]

    async def flush(self) -> None:
        await self.session.flush()
