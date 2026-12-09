import uuid

from fastapi import APIRouter, status

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.screening.dependencies import ScreeningServiceDep
from app.modules.screening.schemas import (
    OverrideRequest,
    ScreeningListResponse,
    ScreeningRunResult,
    ShortlistRequest,
    ShortlistResult,
)

router = APIRouter(prefix="/screening", tags=["screening"])


@router.post("/jobs/{job_id}/run", response_model=ScreeningRunResult)
async def run_screening(job_id: uuid.UUID, service: ScreeningServiceDep, _admin: AdminUser):
    """Score the applications of a job in screening (up to 20 per run). Each uses one AI call."""
    return await service.run(job_id)


@router.get("/jobs/{job_id}/results", response_model=ScreeningListResponse)
async def screening_results(job_id: uuid.UUID, service: ScreeningServiceDep, _user: StaffUser):
    """Best score first."""
    return await service.results(job_id)


@router.patch("/applications/{application_id}/override", status_code=status.HTTP_204_NO_CONTENT)
async def override_score(
    application_id: uuid.UUID,
    data: OverrideRequest,
    service: ScreeningServiceDep,
    admin: AdminUser,
):
    """The admin replaces the AI score. The AI score stays visible."""
    await service.override(application_id, data.score, data.note, admin)


@router.post("/jobs/{job_id}/shortlist", response_model=ShortlistResult)
async def approve_shortlist(
    job_id: uuid.UUID, data: ShortlistRequest, service: ScreeningServiceDep, _admin: AdminUser
):
    """Approve the shortlist: exactly these applications. Each new one gets a congratulations email with the MCQ date."""
    return await service.shortlist(job_id, data.application_ids, data.mcq_starts_at)
