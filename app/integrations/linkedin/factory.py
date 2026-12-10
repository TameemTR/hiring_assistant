from functools import lru_cache

from app.integrations.linkedin.base import LinkedInPoster
from app.integrations.linkedin.mock_poster import MockLinkedInPoster


@lru_cache
def get_linkedin_poster() -> LinkedInPoster:
    # Real "Share on LinkedIn" (w_member_social) comes later; "mock" is the only provider for now.
    return MockLinkedInPoster()
