import logging
import uuid

logger = logging.getLogger("uvicorn.error")


class MockLinkedInPoster:
    """Fake poster for dev, nothing goes to LinkedIn."""

    provider = "mock"

    async def share(self, *, text: str) -> str:
        logger.info("[MOCK LINKEDIN - nothing was really posted] %d characters", len(text))
        return f"https://www.linkedin.com/feed/update/mock-{uuid.uuid4().hex[:12]}"
