import uuid
from datetime import datetime, timedelta

from app.integrations.calendar.base import CalendarEvent
from app.integrations.calendar.slots import DHAKA


class MockCalendarClient:
    """Development stand-in: no real calendar is read or written. Always labelled as mock.

    It pretends HR has a lunch break every day (13:00-14:00 Bangladesh time) so the free-slot search has
    something to avoid, and it makes up a Meet link that does not work.
    """

    provider = "mock"

    async def busy_slots(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        day = start.astimezone(DHAKA).replace(hour=0, minute=0, second=0, microsecond=0)
        busy = []
        while day < end:
            busy.append((day.replace(hour=13), day.replace(hour=14)))
            day += timedelta(days=1)
        return busy

    async def create_event(
        self, *, title: str, start: datetime, end: datetime, description: str
    ) -> CalendarEvent:
        code = uuid.uuid4().hex[:10]
        return CalendarEvent(
            event_id=f"mock-{code}",
            meet_link=f"https://meet.example.com/mock-{code[:3]}-{code[3:7]}-{code[7:]} (MOCK link, not a real meeting)",
            start=start,
            end=end,
        )

    async def add_guests(self, event_id: str, emails: list[str]) -> None:
        return None  # nothing to invite in mock mode
