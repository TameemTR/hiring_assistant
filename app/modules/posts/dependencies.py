from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.linkedin.base import LinkedInPoster
from app.integrations.linkedin.factory import get_linkedin_poster
from app.integrations.llm.base import LLMClient
from app.integrations.llm.factory import get_llm_client
from app.modules.jobs.dependencies import get_job_repository
from app.modules.jobs.repositories import JobRepository
from app.modules.posts.repositories import JobPostRepository
from app.modules.posts.services import JobPostService


def get_job_post_repository(session: SessionDep) -> JobPostRepository:
    return JobPostRepository(session)


def get_job_post_service(
    posts: Annotated[JobPostRepository, Depends(get_job_post_repository)],
    jobs: Annotated[JobRepository, Depends(get_job_repository)],
    llm: Annotated[LLMClient, Depends(get_llm_client)],
    poster: Annotated[LinkedInPoster, Depends(get_linkedin_poster)],
) -> JobPostService:
    return JobPostService(posts, jobs, llm, poster)


JobPostServiceDep = Annotated[JobPostService, Depends(get_job_post_service)]
