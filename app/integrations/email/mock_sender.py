import logging

from app.integrations.email.base import EmailError

logger = logging.getLogger("uvicorn.error")

# Addresses at this domain "fail" in mock mode, so retry can be tested.
FAIL_DOMAIN = "@fail.example.com"


class MockEmailSender:
    """Development stand-in: no email leaves the computer. Always labelled as mock.

    The body (it can hold a personal exam link) is never logged.
    """

    provider = "mock"

    async def send(self, *, to_email: str, subject: str, body: str) -> None:
        if to_email.lower().endswith(FAIL_DOMAIN):
            raise EmailError("Simulated failure (mock mode).")
        logger.info("[MOCK EMAIL - nothing was really sent] subject=%r", subject)
