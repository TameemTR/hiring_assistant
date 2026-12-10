import uuid

from fastapi import APIRouter

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.interviews.dependencies import InterviewServiceDep
from app.modules.interviews.schemas import ApproveRequest, ApproveResult, InterviewListResponse

router = APIRouter(prefix="/interviews", tags=["interviews"])


@router.post("/jobs/{job_id}/approve", response_model=ApproveResult)
async def approve_for_interview(
    job_id: uuid.UUID, data: ApproveRequest, service: InterviewServiceDep, _admin: AdminUser
):
    """Approve applicants who passed the MCQ. Each gets a free slot in the HR calendar and an email with the date."""
    return await service.approve(job_id, data.application_ids, data.not_before)


@router.get("/jobs/{job_id}", response_model=InterviewListResponse)
async def list_interviews(job_id: uuid.UUID, service: InterviewServiceDep, _user: StaffUser):
    """Interviews of a job, in time order."""
    return await service.list_interviews(job_id)
