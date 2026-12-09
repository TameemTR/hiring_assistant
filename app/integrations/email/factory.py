from functools import lru_cache

from app.integrations.email.base import EmailSender
from app.integrations.email.mock_sender import MockEmailSender


@lru_cache
def get_email_sender() -> EmailSender:
    # Real Gmail API sending comes later; "mock" is the only provider for now.
    return MockEmailSender()
