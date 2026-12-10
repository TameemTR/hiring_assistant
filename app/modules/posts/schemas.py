import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.modules.posts.models import PostStatus

# LinkedIn allows 3000 characters in a member post.
MAX_POST_CHARS = 3000


class PostEdit(BaseModel):
    text: str = Field(min_length=20, max_length=MAX_POST_CHARS)


class MarkPosted(BaseModel):
    """Fallback: the admin posted the text by hand."""

    post_url: HttpUrl | None = Field(default=None, description="Link to the LinkedIn post (optional)")


class PostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    text: str
    status: PostStatus
    drafted_by: str
    posted_via: str | None
    post_url: str | None
    posted_at: datetime | None
    apply_url: str
    created_at: datetime
    updated_at: datetime
