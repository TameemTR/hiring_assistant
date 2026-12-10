from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import SessionDep
from app.modules.applications.controllers import public_router as public_applications_router
from app.modules.applications.controllers import router as applications_router
from app.modules.auth.controllers import router as auth_router
from app.modules.chat.controllers import router as chat_router
from app.modules.exams.controllers import public_router as public_exams_router
from app.modules.exams.controllers import router as exams_router
from app.modules.interviews.controllers import public_router as public_terms_router
from app.modules.interviews.controllers import router as interviews_router
from app.modules.jobs.controllers import router as jobs_router
from app.modules.knowledge.controllers import router as knowledge_router
from app.modules.notifications.controllers import router as notifications_router
from app.modules.policies.controllers import router as policies_router
from app.modules.posts.controllers import router as posts_router
from app.modules.screening.controllers import router as screening_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(jobs_router)
router.include_router(posts_router)
router.include_router(applications_router)
router.include_router(screening_router)
router.include_router(exams_router)
router.include_router(interviews_router)
router.include_router(notifications_router)
router.include_router(public_applications_router)
router.include_router(public_exams_router)
router.include_router(public_terms_router)
router.include_router(chat_router)
router.include_router(policies_router)
router.include_router(knowledge_router)


@router.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok", "app": get_settings().APP_NAME}


@router.get("/health/db", tags=["health"])
async def health_db(session: SessionDep) -> dict[str, str]:
    version = (await session.execute(text("SELECT version();"))).scalar_one()
    ext = await session.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
    )
    return {
        "database": "connected",
        "version": version,
        "has_vector": "yes" if ext.scalar_one_or_none() else "no",
    }
