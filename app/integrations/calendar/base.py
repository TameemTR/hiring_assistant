from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.core.exceptions import AppError


class CalendarError(AppError):
    """The calendar service failed. Shown to users as a clean 502."""

    status_code = 502
    code = "calendar_unavailable"
    message = "The calendar service is not available right now. Please try again."


@dataclass
class CalendarEvent:
    event_id: str
    meet_link: str
    start: datetime
    end: datetime


class CalendarClient(Protocol):
    """The HR calendar. A real Google Calendar client will follow the same shape."""

    provider: str

    async def busy_slots(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Times in [start, end) when HR is already busy."""
        ...

    async def create_event(
        self, *, title: str, start: datetime, end: datetime, description: str
    ) -> CalendarEvent:
        """Create the event with a Meet link and NO guests: nobody is invited, so the link is not shared early."""
        ...

    async def add_guests(self, event_id: str, emails: list[str]) -> None:
        """Invite the guests (done 12 hours before the interview)."""
        ...
