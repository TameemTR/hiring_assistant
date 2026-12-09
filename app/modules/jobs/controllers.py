import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.jobs.dependencies import JobServiceDep
from app.modules.jobs.models import JobStatus
from app.modules.jobs.schemas import (
    DueJobResult,
    JobCreate,
    JobExtend,
    JobListResponse,
    JobResponse,
    JobUpdate,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(data: JobCreate, service: JobServiceDep, admin: AdminUser):
    return await service.create(data, admin)


@router.post("/process-due", response_model=list[DueJobResult])
async def process_due_jobs(service: JobServiceDep, _admin: AdminUser):
    """Run the deadline check now (it also runs by itself). Safe to call twice."""
    return await service.process_deadlines()


@router.get("", response_model=JobListResponse)
async def list_jobs(
    service: JobServiceDep,
    _user: StaffUser,
    title: Annotated[str | None, Query(max_length=200, description="Search in title")] = None,
    status: Annotated[JobStatus | None, Query(description="Filter by status")] = None,
    company: Annotated[str | None, Query(max_length=150)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await service.list(
        title=title, status=status, company=company, limit=limit, offset=offset
    )
    return JobListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: uuid.UUID, service: JobServiceDep, _user: StaffUser):
    return await service.get(job_id)


@router.patch("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: uuid.UUID, data: JobUpdate, service: JobServiceDep, _admin: AdminUser
):
    return await service.update(job_id, data)


@router.post("/{job_id}/extend", response_model=JobResponse)
async def extend_job(
    job_id: uuid.UUID, data: JobExtend, service: JobServiceDep, _admin: AdminUser
):
    """Add days to the deadline and reopen the job for applications."""
    return await service.extend(job_id, data.extra_days)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(job_id: uuid.UUID, service: JobServiceDep, _admin: AdminUser):
    await service.delete(job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
