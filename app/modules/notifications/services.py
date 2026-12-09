import logging
import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, NotFoundError
from app.integrations.email.base import EmailError, EmailSender
from app.modules.notifications.models import EmailOutbox, EmailStatus
from app.modules.notifications.repositories import NotificationRepository
from app.modules.notifications.schemas import SendSummary

logger = logging.getLogger("uvicorn.error")

MAX_PER_RUN = 50


class NotificationService:
    def __init__(self, repository: NotificationRepository, sender: EmailSender) -> None:
        self.repository = repository
        self.sender = sender

    async def queue(
        self,
        *,
        application_id: uuid.UUID | None,
        kind: str,
        dedupe_key: str,
        to_email: str,
        subject: str,
        body: str,
    ) -> bool:
        """Put an email in the outbox. Queueing the same dedupe_key again does nothing."""
        return await self.repository.add_if_new(
            application_id=application_id,
            kind=kind,
            dedupe_key=dedupe_key,
            to_email=to_email,
            subject=subject,
            body=body,
        )

    async def _send_one(self, email: EmailOutbox) -> bool:
        email.attempts += 1
        try:
            await self.sender.send(to_email=email.to_email, subject=email.subject, body=email.body)
        except EmailError as exc:
            email.status = EmailStatus.FAILED
            email.last_error = str(exc)[:300]
            return False
        except Exception:
            logger.exception("unexpected email error")
            email.status = EmailStatus.FAILED
            email.last_error = "Unexpected error while sending."
            return False
        email.status = EmailStatus.SENT
        email.last_error = None
        email.provider = self.sender.provider
        email.sent_at = datetime.now(UTC)
        return True

    async def send_pending(self) -> SendSummary:
        sent = failed = 0
        for email in await self.repository.lock_pending(MAX_PER_RUN):
            if await self._send_one(email):
                sent += 1
            else:
                failed += 1
        return SendSummary(
            sent=sent,
            failed=failed,
            message="Nothing was waiting." if sent + failed == 0 else f"{sent} sent, {failed} failed.",
        )

    async def retry(self, email_id: uuid.UUID) -> EmailOutbox:
        email = await self.repository.get(email_id)
        if email is None:
            raise NotFoundError("Email not found.")
        if email.status != EmailStatus.FAILED:
            raise ConflictError("Only a failed email can be retried.")
        await self._send_one(email)
        return email

    async def list(self, *, status: EmailStatus | None, limit: int, offset: int):
        return await self.repository.list(status=status, limit=limit, offset=offset)
