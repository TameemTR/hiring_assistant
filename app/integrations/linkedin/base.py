from typing import Protocol

from app.core.exceptions import AppError


class LinkedInError(AppError):
    """Posting to LinkedIn failed. The admin can still copy the text and post by hand."""

    status_code = 502
    code = "linkedin_unavailable"
    message = "LinkedIn is not available right now. Copy the text, post it yourself, then mark it as posted."


class LinkedInPoster(Protocol):
    provider: str

    async def share(self, *, text: str) -> str:
        """Post the text to the connected member profile and return the post URL."""
        ...
