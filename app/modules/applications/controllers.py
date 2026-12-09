import uuid
from typing import Annotated

from fastapi import APIRouter, Form, Query, Response, UploadFile, status
from pydantic import EmailStr

from app.modules.applications.cv import MAX_CV_BYTES
from app.modules.applications.dependencies import IntakeServiceDep, StaffServiceDep
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.schemas import (
    ApplicationListResponse,
    ApplicationReceipt,
    PublicJobResponse,
)
from app.modules.auth.dependencies import StaffUser

# No login: applicants use only public links.
public_router = APIRouter(prefix="/public", tags=["public application"])
router = APIRouter(prefix="/applications", tags=["applications"])


@public_router.get("/jobs/{job_id}", response_model=PublicJobResponse)
async def public_job(job_id: uuid.UUID, service: IntakeServiceDep):
    """The job an applicant sees on the application page."""
    job = await service.get_open_job(job_id)
    return PublicJobResponse(
        id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        description=job.description,
        required_skills=job.required_skills,
        deadline_at=service.deadline_of(job),
    )


@public_router.post(
    "/jobs/{job_id}/applications",
    response_model=ApplicationReceipt,
    status_code=status.HTTP_201_CREATED,
)
async def apply(
    job_id: uuid.UUID,
    service: IntakeServiceDep,
    full_name: Annotated[str, Form(min_length=2, max_length=120)],
    email: Annotated[EmailStr, Form(max_length=255)],
    cv: UploadFile,
    phone: Annotated[str | None, Form(max_length=30)] = None,
):
    """Apply with a PDF CV (up to 2 MB). The same email can apply once per job."""
    # Read one byte past the limit: enough to know it is too big.
    data = await cv.read(MAX_CV_BYTES + 1)
    application, job = await service.submit(
        job_id,
        full_name=full_name,
        email=email,
        phone=phone,
        filename=cv.filename,
        data=data,
    )
    return ApplicationReceipt(
        application_id=application.id,
        job_title=job.title,
        message="Your application was received.",
    )


@router.get("", response_model=ApplicationListResponse)
async def list_applications(
    service: StaffServiceDep,
    _user: StaffUser,
    job_id: Annotated[uuid.UUID | None, Query(description="Only this job")] = None,
    status: Annotated[ApplicationStatus | None, Query(description="Filter by status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await service.list(
        job_id=job_id, status=status, limit=limit, offset=offset
    )
    return ApplicationListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{application_id}/cv", response_class=Response)
async def download_cv(
    application_id: uuid.UUID, service: StaffServiceDep, _user: StaffUser
):
    """Download the applicant's PDF."""
    pdf = await service.get_cv(application_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="cv-{application_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )
