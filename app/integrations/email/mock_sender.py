import logging

from app.integrations.email.base import EmailError

logger = logging.getLogger("uvicorn.error")

# emails to this domain fail on purpose, to test retry
FAIL_DOMAIN = "@fail.example.com"


class MockEmailSender:
    """Fake sender for dev. Nothing is sent and the body is never logged."""

    provider = "mock"

    async def send(self, *, to_email: str, subject: str, body: str) -> None:
        if to_email.lower().endswith(FAIL_DOMAIN):
            raise EmailError("Simulated failure (mock mode).")
        logger.info("[MOCK EMAIL - nothing was really sent] subject=%r", subject)
