from pydantic import BaseModel


class PolicyUploadResult(BaseModel):
    name: str
    chunks: int
