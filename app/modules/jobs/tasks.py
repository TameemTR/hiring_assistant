"""Background deadline check. The work itself lives in JobService.process_deadlines."""

import asyncio
import logging

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.services import JobService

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
