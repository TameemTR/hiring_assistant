from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.email.base import EmailSender
from app.integrations.email.factory import get_email_sender
from app.modules.notifications.repositories import NotificationRepository
from app.modules.notifications.services import NotificationService


def get_notification_repository(session: SessionDep) -> NotificationRepository:
    return NotificationRepository(session)


def get_notification_service(
    repository: Annotated[NotificationRepository, Depends(get_notification_repository)],
    sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> NotificationService:
    return NotificationService(repository, sender)


NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
