"""Background deadline check. The work itself lives in JobService.process_deadlines."""

import asyncio
import logging

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.integrations.calendar.factory import get_calendar_client
from app.integrations.email.factory import get_email_sender
from app.modules.exams.repositories import ExamRepository
from app.modules.exams.services import ExamLinkService
from app.modules.interviews.repositories import InterviewRepository
from app.modules.interviews.services import InterviewLinkService
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.services import JobService
from app.modules.notifications.repositories import NotificationRepository
from app.modules.notifications.services import NotificationService

logger = logging.getLogger("uvicorn.error")


async def run_due_work_once() -> None:
    async with SessionLocal() as session:
        try:
            handled = await JobService(JobRepository(session)).process_deadlines()
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    for item in handled:
        logger.info("deadline passed: %s -> %s (%s applications)", item.title, item.new_status.value, item.applications)

    # Personal MCQ links (1 hour before the start): the attempt and its email are made together.
    async with SessionLocal() as session:
        try:
            notifications = NotificationService(NotificationRepository(session), get_email_sender())
            links = await ExamLinkService(ExamRepository(session), notifications).queue_links()
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    if links:
        logger.info("exam links queued: %s", links)

    # Meet links (12 hours before an interview, or at once if it is closer): guests invited, emails queued.
    async with SessionLocal() as session:
        try:
            notifications = NotificationService(NotificationRepository(session), get_email_sender())
            sent = await InterviewLinkService(
                InterviewRepository(session), get_calendar_client(), notifications
            ).send_links()
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    if sent:
        logger.info("interview links queued: %s", sent)

    # Queued emails are sent in the same run (rows are locked, so a second run never sends one twice).
    async with SessionLocal() as session:
        try:
            summary = await NotificationService(NotificationRepository(session), get_email_sender()).send_pending()
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    if summary.sent or summary.failed:
        logger.info("emails: %s", summary.message)


async def due_work_loop() -> None:
    """Runs once at start, then on an interval. A failure must never stop the app."""
    interval = get_settings().DUE_WORK_INTERVAL_SECONDS
    while True:
        try:
            await run_due_work_once()
        except Exception:
            logger.exception("deadline check failed")
        if interval <= 0:
            return
        await asyncio.sleep(interval)
