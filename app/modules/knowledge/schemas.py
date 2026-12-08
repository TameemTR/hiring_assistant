from datetime import datetime

from pydantic import BaseModel


class PolicyDocument(BaseModel):
    name: str
    chunks: int
    updated_at: datetime


class SearchHit(BaseModel):
    document: str
    section: str
    content: str
    similarity: float


class SearchResponse(BaseModel):
    found: bool
    results: list[SearchHit]
