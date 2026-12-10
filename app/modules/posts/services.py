import uuid
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.integrations.linkedin.base import LinkedInPoster
from app.integrations.llm.base import LLMClient, LLMError
from app.integrations.llm.prompts import LINKEDIN_POST_SYSTEM_PROMPT
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository
from app.modules.posts.models import JobPost, PostStatus
from app.modules.posts.repositories import JobPostRepository
from app.modules.posts.schemas import MAX_POST_CHARS, PostResponse


def apply_url(job_id: uuid.UUID) -> str:
    return f"{get_settings().PUBLIC_BASE_URL.rstrip('/')}/ui/apply.html?job={job_id}"


def build_prompt(job: Job, link: str) -> str:
    skills = ", ".join(job.required_skills) or "not listed"
    # Job text is written by the admin, but it is still kept inside tags and treated as data.
    return (
        "<job>\n"
        f"Title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n"
        f"Required skills: {skills}\nApplications close: {job.deadline_at:%d %B %Y}\n"
        f"Description:\n{job.description[:3000]}\n"
        "</job>\n"
        f"APPLY_LINK: {link}"
    )


def with_link(text: str, link: str) -> str:
    """The apply link must be in the post; add it if the model left it out, and stay within LinkedIn's limit."""
    text = text.strip()
    if link not in text:
        text = f"{text}\n\nApply here: {link}"
    if len(text) > MAX_POST_CHARS:
        tail = f"\n\nApply here: {link}"
        text = text.replace(tail, "")[: MAX_POST_CHARS - len(tail)].rstrip() + tail
    return text


class JobPostService:
    def __init__(
        self, posts: JobPostRepository, jobs: JobRepository, llm: LLMClient, poster: LinkedInPoster
    ) -> None:
        self.posts = posts
        self.jobs = jobs
        self.llm = llm
        self.poster = poster

    async def _job(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job

    @staticmethod
    def _response(post: JobPost) -> PostResponse:
        fields = {name: getattr(post, name) for name in PostResponse.model_fields if name != "apply_url"}
        return PostResponse(**fields, apply_url=apply_url(post.job_id))

    async def get(self, job_id: uuid.UUID) -> PostResponse:
        await self._job(job_id)
        post = await self.posts.get_by_job(job_id)
        if post is None:
            raise NotFoundError("No LinkedIn post for this job yet.")
        return self._response(post)

    async def draft(self, job_id: uuid.UUID) -> PostResponse:
        """The AI writes a post with the application link. The admin reviews it before anything is posted."""
        job = await self._job(job_id)
        if job.status != JobStatus.PUBLISHED:
            raise ConflictError("Publish the job first: the post links to its application form.")
        post = await self.posts.get_by_job_for_update(job_id)
        if post and post.status == PostStatus.POSTED and post.posted_at and job.published_at \
                and post.posted_at >= job.published_at:
            raise ConflictError("This job is already posted. Repost the job first to write a new post.")

        link = apply_url(job.id)
        response = await self.llm.complete(
            instructions=LINKEDIN_POST_SYSTEM_PROMPT,
            input_items=[{"role": "user", "content": build_prompt(job, link)}],
        )
        if not response.text.strip():
            raise LLMError()
        text = with_link(response.text, link)

        if post is None:
            post = await self.posts.add(JobPost(job_id=job.id, text=text, drafted_by=self.llm.provider))
        else:  # new draft (first draft replaced, or a repost)
            post.text = text
            post.status = PostStatus.DRAFT
            post.drafted_by = self.llm.provider
            post.posted_via = post.post_url = post.posted_at = None
            post = await self.posts.save(post)
        return self._response(post)

    async def _draft_for_update(self, job_id: uuid.UUID) -> JobPost:
        await self._job(job_id)
        post = await self.posts.get_by_job_for_update(job_id)
        if post is None:
            raise NotFoundError("No LinkedIn post for this job yet.")
        if post.status != PostStatus.DRAFT:
            raise ConflictError("This post is already posted and cannot change.")
        return post

    async def edit(self, job_id: uuid.UUID, text: str) -> PostResponse:
        post = await self._draft_for_update(job_id)
        link = apply_url(job_id)
        if link not in text:
            raise InvalidInputError(f"Keep the application link in the post: {link}")
        post.text = text.strip()
        return self._response(await self.posts.save(post))

    async def share(self, job_id: uuid.UUID) -> PostResponse:
        """Post the reviewed draft to the connected LinkedIn profile (mock for now)."""
        post = await self._draft_for_update(job_id)
        post.post_url = await self.poster.share(text=post.text)
        post.posted_via = self.poster.provider
        post.status = PostStatus.POSTED
        post.posted_at = datetime.now(UTC)
        return self._response(await self.posts.save(post))

    async def mark_posted(self, job_id: uuid.UUID, url: str | None) -> PostResponse:
        """Fallback: the admin copied the text and posted it by hand."""
        post = await self._draft_for_update(job_id)
        post.post_url = url
        post.posted_via = "manual"
        post.status = PostStatus.POSTED
        post.posted_at = datetime.now(UTC)
        return self._response(await self.posts.save(post))
