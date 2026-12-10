from functools import lru_cache

from app.integrations.email.base import EmailSender
from app.integrations.email.mock_sender import MockEmailSender


@lru_cache
def get_email_sender() -> EmailSender:
    # only mock for now (Gmail later)
    return MockEmailSender()
