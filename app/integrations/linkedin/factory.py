from functools import lru_cache

from app.integrations.linkedin.base import LinkedInPoster
from app.integrations.linkedin.mock_poster import MockLinkedInPoster


@lru_cache
def get_linkedin_poster() -> LinkedInPoster:
    # only mock for now
    return MockLinkedInPoster()
