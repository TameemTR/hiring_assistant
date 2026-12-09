import asyncio
import json
import random
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.core.security import hash_link_token, new_link_token
from app.modules.auth.models import User
from app.modules.exams.models import Exam, ExamQuestion, ExamStatus
from app.modules.exams.question_bank import (
    ParsedQuestion,
    extract_text,
    parse_questions,
    validate_pdf_bytes,
)
from app.modules.exams.repositories import ExamRepository
from app.modules.exams.schemas import ExamPreview, ExamQuestionResponse, ExamSettings
from app.modules.jobs.models import Job, JobStatus
from app.modules.jobs.repositories import JobRepository
from app.modules.notifications.services import NotificationService
from app.modules.screening.services import DHAKA

_random = random.SystemRandom()


def parse_topic_split(raw: str | None) -> dict[str, int] | None:
    """The form sends the split as JSON text, for example {"Python": 5, "SQL": 3}."""
    if raw is None or not raw.strip():
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        raise InvalidInputError('topic_split must be JSON like {"Python": 5, "SQL": 3}.') from None
    if (
        not isinstance(value, dict)
        or not value
        or not all(isinstance(k, str) and isinstance(n, int) and not isinstance(n, bool) and n >= 1 for k, n in value.items())
    ):
        raise InvalidInputError("topic_split must map each topic to a whole number of 1 or more.")
    return value


def pick_questions(
    bank: list[ParsedQuestion], total: int, topic_split: dict[str, int] | None
) -> set[int]:
    """Choose which questions go into the exam (their positions). Plain code, no AI."""
    if not topic_split:
        if total > len(bank):
            raise InvalidInputError(f"The PDF has {len(bank)} questions, fewer than the {total} asked for.")
        return {q.position for q in _random.sample(bank, total)}

    if sum(topic_split.values()) != total:
        raise InvalidInputError("The numbers in topic_split must add up to total_questions.")
    by_topic: dict[str, list[ParsedQuestion]] = {}
    for question in bank:
        by_topic.setdefault(question.topic.casefold(), []).append(question)

    chosen: set[int] = set()
    for topic, wanted in topic_split.items():
        pool = by_topic.get(topic.strip().casefold())
        if not pool:
            known = ", ".join(sorted({q.topic for q in bank}))
            raise InvalidInputError(f'The PDF has no topic "{topic}". Topics in the PDF: {known}.')
        if wanted > len(pool):
            raise InvalidInputError(f'Topic "{topic}" has {len(pool)} questions in the PDF, fewer than {wanted}.')
        chosen |= {q.position for q in _random.sample(pool, wanted)}
    return chosen


class ExamService:
    def __init__(self, exams: ExamRepository, jobs: JobRepository) -> None:
        self.exams = exams
        self.jobs = jobs

    async def _job(self, job_id: uuid.UUID) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job

    async def _exam(self, job_id: uuid.UUID) -> Exam:
        await self._job(job_id)
        exam = await self.exams.get_by_job(job_id)
        if exam is None:
            raise NotFoundError("This job has no exam yet.")
        return exam

    async def create(
        self, job_id: uuid.UUID, admin: User, filename: str | None, data: bytes, settings: ExamSettings
    ) -> ExamPreview:
        job = await self._job(job_id)
        if job.status == JobStatus.CLOSED:
            raise ConflictError("This job is closed.")
        if await self.exams.get_by_job(job.id) is not None:
            raise ConflictError("This job already has an exam. Delete the draft first to upload a new PDF.")

        name = validate_pdf_bytes(filename, data)
        text = await asyncio.to_thread(extract_text, data)  # PDF reading is CPU work
        bank = parse_questions(text)
        if not bank:
            raise InvalidInputError("No questions found in the PDF.")
        chosen = pick_questions(bank, settings.total_questions, settings.topic_split)

        exam = await self.exams.add(
            Exam(
                job_id=job.id,
                total_questions=settings.total_questions,
                marks_per_question=settings.marks_per_question,
                duration_minutes=settings.duration_minutes,
                window_minutes=settings.window_minutes,
                shuffle=settings.shuffle,
                topic_split=settings.topic_split,
                source_filename=name,
                created_by=admin.id,
            )
        )
        await self.exams.add_questions(
            [
                ExamQuestion(
                    exam_id=exam.id,
                    position=q.position,
                    topic=q.topic,
                    text=q.text,
                    options=q.options,
                    correct_index=q.correct_index,
                    selected=q.position in chosen,
                )
                for q in bank
            ]
        )
        return await self.preview(job.id)

    async def preview(self, job_id: uuid.UUID) -> ExamPreview:
        exam = await self._exam(job_id)
        questions = await self.exams.list_questions(exam.id)
        return ExamPreview(
            id=exam.id,
            job_id=exam.job_id,
            status=exam.status,
            total_questions=exam.total_questions,
            marks_per_question=exam.marks_per_question,
            max_score=exam.total_questions * exam.marks_per_question,
            duration_minutes=exam.duration_minutes,
            window_minutes=exam.window_minutes,
            shuffle=exam.shuffle,
            topic_split=exam.topic_split,
            source_filename=exam.source_filename,
            bank_size=len(questions),
            bank_topics=dict(Counter(q.topic for q in questions)),
            selected=[
                ExamQuestionResponse(
                    position=q.position,
                    topic=q.topic,
                    text=q.text,
                    options=q.options,
                    correct_index=q.correct_index,
                )
                for q in questions
                if q.selected
            ],
            created_at=exam.created_at,
        )

    async def approve(self, job_id: uuid.UUID) -> ExamPreview:
        exam = await self._exam(job_id)
        if exam.status == ExamStatus.APPROVED:
            raise ConflictError("This exam is already approved.")
        picked = sum(1 for q in await self.exams.list_questions(exam.id) if q.selected)
        if picked != exam.total_questions:
            raise ConflictError("The selected questions do not match the exam size.")
        exam.status = ExamStatus.APPROVED
        await self.exams.session.flush()
        return await self.preview(job_id)

    async def delete_draft(self, job_id: uuid.UUID) -> None:
        exam = await self._exam(job_id)
        if exam.status == ExamStatus.APPROVED:
            raise ConflictError("An approved exam cannot be deleted.")
        await self.exams.delete(exam)


def exam_link_email_body(name: str, job: Job, exam: Exam, link: str) -> str:
    start = job.mcq_starts_at.astimezone(DHAKA)
    end = start + timedelta(minutes=exam.window_minutes)
    return (
        f"Dear {name},\n\n"
        f"Your MCQ test for {job.title} at {job.company} opens on "
        f"{start.strftime('%A, %d %B %Y at %I:%M %p')} (Bangladesh time).\n\n"
        f"Your personal link:\n{link}\n\n"
        f"- You can start from the opening time until {end.strftime('%I:%M %p')}. After that the link stops working.\n"
        f"- The test has {exam.total_questions} questions and you have {exam.duration_minutes} minutes once you start.\n"
        "- You have one attempt only. Do not share this link: it works for you alone.\n\n"
        f"Good luck!\n{job.company} Hiring Team"
    )


class ExamLinkService:
    """Creates each shortlisted applicant's one attempt and queues the personal link email."""

    def __init__(self, exams: ExamRepository, notifications: NotificationService) -> None:
        self.exams = exams
        self.notifications = notifications

    async def queue_links(self, now: datetime | None = None) -> int:
        """Safe to run twice: an applicant who has an attempt is never picked again.

        The attempt and the email are made in one transaction, so a failure leaves neither.
        The raw token exists only inside the email text; the database keeps its hash.
        """
        now = now or datetime.now(UTC)
        base = get_settings().PUBLIC_BASE_URL.rstrip("/")
        queued = 0
        for exam, job in await self.exams.exams_needing_links(now):
            expires_at = job.mcq_starts_at + timedelta(minutes=exam.window_minutes)
            for application in await self.exams.waiting_applicants(job.id):
                token = new_link_token()
                created = await self.exams.add_attempt_if_new(
                    exam_id=exam.id,
                    application_id=application.id,
                    token_hash=hash_link_token(token),
                    expires_at=expires_at,
                )
                if not created:
                    continue
                await self.notifications.queue(
                    application_id=application.id,
                    kind="exam_link",
                    dedupe_key=f"exam_link:{application.id}",
                    to_email=application.email,
                    subject=f"Your MCQ test link for {job.title} at {job.company}",
                    body=exam_link_email_body(
                        application.full_name, job, exam, f"{base}/ui/exam.html?token={token}"
                    ),
                )
                queued += 1
        return queued
