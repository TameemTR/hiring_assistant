from functools import lru_cache

from app.integrations.calendar.base import CalendarClient
from app.integrations.calendar.mock_client import MockCalendarClient


@lru_cache
def get_calendar_client() -> CalendarClient:
    # only mock for now
    return MockCalendarClient()
