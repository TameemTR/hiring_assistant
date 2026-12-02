from fastapi import APIRouter
from app.core.config import settings

router = APIRouter(prefix="/app/v1")

@router.get("/health")
async def health():
    return {"status": "ok", "app": settings.APP_NAME}