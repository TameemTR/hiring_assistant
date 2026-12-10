import uuid

from fastapi import APIRouter, status

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.posts.dependencies import JobPostServiceDep
from app.modules.posts.schemas import MarkPosted, PostEdit, PostResponse

router = APIRouter(prefix="/posts", tags=["linkedin posts"])


@router.post("/jobs/{job_id}/draft", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def draft_post(job_id: uuid.UUID, service: JobPostServiceDep, _admin: AdminUser):
    """The AI writes a LinkedIn post with the application link. Nothing is posted yet."""
    return await service.draft(job_id)


@router.get("/jobs/{job_id}", response_model=PostResponse)
async def get_post(job_id: uuid.UUID, service: JobPostServiceDep, _user: StaffUser):
    return await service.get(job_id)


@router.patch("/jobs/{job_id}", response_model=PostResponse)
async def edit_post(job_id: uuid.UUID, data: PostEdit, service: JobPostServiceDep, _admin: AdminUser):
    """The admin edits the draft. The application link must stay in the text."""
    return await service.edit(job_id, data.text)


@router.post("/jobs/{job_id}/share", response_model=PostResponse)
async def share_post(job_id: uuid.UUID, service: JobPostServiceDep, _admin: AdminUser):
    """Post the reviewed draft to the connected LinkedIn profile (mock mode for now)."""
    return await service.share(job_id)


@router.post("/jobs/{job_id}/mark-posted", response_model=PostResponse)
async def mark_posted(
    job_id: uuid.UUID, data: MarkPosted, service: JobPostServiceDep, _admin: AdminUser
):
    """Fallback: you copied the text and posted it yourself."""
    return await service.mark_posted(job_id, str(data.post_url) if data.post_url else None)
