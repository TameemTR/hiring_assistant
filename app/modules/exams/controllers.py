import uuid
from typing import Annotated

from fastapi import APIRouter, Form, Response, UploadFile, status

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.exams.dependencies import ExamLinkServiceDep, ExamServiceDep, ExamTakingServiceDep
from app.modules.exams.question_bank import MAX_BANK_BYTES
from app.modules.exams.schemas import (
    ExamPreview,
    ExamResults,
    ExamSettings,
    PublicExamInfo,
    StartedExam,
    SubmitReceipt,
    SubmitRequest,
)
from app.modules.exams.services import parse_topic_split

# Admin only: the preview shows the correct answers.
router = APIRouter(prefix="/exams", tags=["exams"])
# No login: the applicant's personal link (token) is the only key.
public_router = APIRouter(prefix="/public/exams", tags=["public exam"])


@router.post("/jobs/{job_id}", response_model=ExamPreview, status_code=status.HTTP_201_CREATED)
async def create_exam(
    job_id: uuid.UUID,
    service: ExamServiceDep,
    admin: AdminUser,
    question_pdf: UploadFile,
    total_questions: Annotated[int, Form(ge=1, le=50)],
    duration_minutes: Annotated[int, Form(ge=5, le=180)],
    marks_per_question: Annotated[int, Form(ge=1, le=10)] = 1,
    window_minutes: Annotated[int, Form(ge=15, le=1440, description="How long after the start time applicants can still begin")] = 60,
    shuffle: Annotated[bool, Form()] = True,
    topic_split: Annotated[str | None, Form(description='JSON, for example {"Python": 5, "SQL": 3}')] = None,
):
    """Upload the question PDF and set the pattern. The questions are picked by code, as a draft."""
    data = await question_pdf.read(MAX_BANK_BYTES + 1)  # one byte past the limit is enough to refuse it
    settings = ExamSettings(
        total_questions=total_questions,
        marks_per_question=marks_per_question,
        duration_minutes=duration_minutes,
        window_minutes=window_minutes,
        shuffle=shuffle,
        topic_split=parse_topic_split(topic_split),
    )
    return await service.create(job_id, admin, question_pdf.filename, data, settings)


@router.post("/send-links")
async def send_links(service: ExamLinkServiceDep, _admin: AdminUser) -> dict[str, int]:
    """Make the personal links due now (1 hour before the MCQ) and queue their emails. Safe to call twice.

    The background loop does this by itself; this button is for demos.
    """
    return {"queued": await service.queue_links()}


@router.get("/jobs/{job_id}", response_model=ExamPreview)
async def exam_preview(job_id: uuid.UUID, service: ExamServiceDep, _admin: AdminUser):
    return await service.preview(job_id)


@router.post("/jobs/{job_id}/approve", response_model=ExamPreview)
async def approve_exam(job_id: uuid.UUID, service: ExamServiceDep, _admin: AdminUser):
    """Only an approved exam can be opened to applicants."""
    return await service.approve(job_id)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_draft_exam(job_id: uuid.UUID, service: ExamServiceDep, _admin: AdminUser):
    """Remove a draft exam so a new PDF can be uploaded."""
    await service.delete_draft(job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/jobs/{job_id}/results", response_model=ExamResults)
async def exam_results(job_id: uuid.UUID, service: ExamServiceDep, _user: StaffUser):
    """Who got a link, who submitted, scores and pass or fail (best first)."""
    return await service.results(job_id)


@public_router.get("/{token}", response_model=PublicExamInfo)
async def public_exam_info(token: str, service: ExamTakingServiceDep):
    """What the link page shows before the test starts. No questions here."""
    return await service.info(token)


@public_router.post("/{token}/start", response_model=StartedExam)
async def public_exam_start(token: str, service: ExamTakingServiceDep):
    """Begin the one attempt. A refresh returns the same questions and end time."""
    return await service.start(token)


@public_router.post("/{token}/submit", response_model=SubmitReceipt)
async def public_exam_submit(token: str, data: SubmitRequest, service: ExamTakingServiceDep):
    """Send the answers once. Graded by code; the applicant is not shown the score."""
    return await service.submit(token, data.answers)
