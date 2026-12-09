import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.notifications.dependencies import NotificationServiceDep
from app.modules.notifications.models import EmailStatus
from app.modules.notifications.schemas import EmailListResponse, EmailResponse, SendSummary

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=EmailListResponse)
async def list_emails(
    service: NotificationServiceDep,
    _user: StaffUser,
    status: Annotated[EmailStatus | None, Query(description="pending, sent or failed")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Every email the app has queued and what happened to it."""
    items, total = await service.list(status=status, limit=limit, offset=offset)
    return EmailListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/send-pending", response_model=SendSummary)
async def send_pending(service: NotificationServiceDep, _admin: AdminUser):
    """Send waiting emails now (up to 50). Safe to run twice: a sent email is never sent again."""
    return await service.send_pending()


@router.post("/{email_id}/retry", response_model=EmailResponse)
async def retry_email(email_id: uuid.UUID, service: NotificationServiceDep, _admin: AdminUser):
    """Try a failed email again."""
    return await service.retry(email_id)
