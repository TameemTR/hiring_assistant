import uuid

from fastapi import APIRouter

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.interviews.dependencies import InterviewLinkServiceDep, InterviewServiceDep, TermsServiceDep
from app.modules.interviews.schemas import (
    AcceptReceipt,
    AcceptTermsRequest,
    ApproveRequest,
    ApproveResult,
    DecisionRequest,
    FeedbackRequest,
    InterviewListResponse,
    InterviewResponse,
    LinkRunResult,
    PublicTermsInfo,
)

router = APIRouter(prefix="/interviews", tags=["interviews"])
public_router = APIRouter(prefix="/public/terms", tags=["public terms"])


@router.post("/jobs/{job_id}/approve", response_model=ApproveResult)
async def approve_for_interview(
    job_id: uuid.UUID, data: ApproveRequest, service: InterviewServiceDep, _admin: AdminUser
):
    """Approve MCQ passers. Each gets a slot and a date email."""
    return await service.approve(job_id, data.application_ids, data.not_before)


@router.post("/send-links", response_model=LinkRunResult)
async def send_interview_links(service: InterviewLinkServiceDep, _admin: AdminUser):
    """Send Meet links now for interviews in the next 12 hours."""
    return LinkRunResult(queued=await service.send_links())


@router.post("/{interview_id}/feedback", response_model=InterviewResponse)
async def record_feedback(
    interview_id: uuid.UUID, data: FeedbackRequest, service: InterviewServiceDep, user: StaffUser
):
    """Interviewer feedback: notes, rating 1-5, recommendation."""
    return await service.add_feedback(interview_id, user.id, data)


@router.post("/{interview_id}/decision", response_model=InterviewResponse)
async def final_decision(
    interview_id: uuid.UUID, data: DecisionRequest, service: InterviewServiceDep, admin: AdminUser
):
    """Admin's final decision. Needs feedback first, can't be changed."""
    return await service.decide(interview_id, admin.id, data.decision)


@router.get("/jobs/{job_id}", response_model=InterviewListResponse)
async def list_interviews(job_id: uuid.UUID, service: InterviewServiceDep, _user: StaffUser):
    """Interviews of a job, in time order."""
    return await service.list_interviews(job_id)


@public_router.get("/{token}", response_model=PublicTermsInfo)
async def public_terms_info(token: str, service: TermsServiceDep):
    """The terms page of a selected applicant. The personal link is the key."""
    return await service.info(token)


@public_router.post("/{token}/accept", response_model=AcceptReceipt)
async def public_terms_accept(token: str, data: AcceptTermsRequest, service: TermsServiceDep):
    """Accept the terms once. Saved with the time and the typed name."""
    return await service.accept(token, data)
