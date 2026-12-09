import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications.models import EmailOutbox, EmailStatus


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add_if_new(
        self,
        *,
        application_id: uuid.UUID | None,
        kind: str,
        dedupe_key: str,
        to_email: str,
        subject: str,
        body: str,
    ) -> bool:
        """Insert unless this dedupe_key exists already. True if a new row was created."""
        stmt = (
            pg_insert(EmailOutbox)
            .values(
                id=uuid.uuid4(),
                application_id=application_id,
                kind=kind,
                dedupe_key=dedupe_key,
                to_email=to_email,
                subject=subject,
                body=body,
                status=EmailStatus.PENDING,
                attempts=0,
            )
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
            .returning(EmailOutbox.id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def lock_pending(self, limit: int) -> Sequence[EmailOutbox]:
        """Rows other workers are not handling right now: two runs never send the same email."""
        result = await self.session.execute(
            select(EmailOutbox)
            .where(EmailOutbox.status == EmailStatus.PENDING)
            .order_by(EmailOutbox.created_at, EmailOutbox.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return result.scalars().all()

    async def get(self, email_id: uuid.UUID) -> EmailOutbox | None:
        result = await self.session.execute(
            select(EmailOutbox).where(EmailOutbox.id == email_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def list(
        self, *, status: EmailStatus | None, limit: int, offset: int
    ) -> tuple[Sequence[EmailOutbox], int]:
        query = select(EmailOutbox)
        count = select(func.count()).select_from(EmailOutbox)
        if status is not None:
            query = query.where(EmailOutbox.status == status)
            count = count.where(EmailOutbox.status == status)
        rows = await self.session.execute(
            query.order_by(EmailOutbox.created_at.desc(), EmailOutbox.id).limit(limit).offset(offset)
        )
        return rows.scalars().all(), (await self.session.scalar(count)) or 0
