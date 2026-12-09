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
from app.modules.exams.models import Exam, ExamAttempt, ExamQuestion, ExamStatus
from app.modules.exams.question_bank import (
    ParsedQuestion,
    extract_text,
    parse_questions,
    validate_pdf_bytes,
)
from app.modules.exams.repositories import ExamRepository
from app.modules.exams.schemas import (
    AttemptResult,
    ExamPreview,
    ExamQuestionResponse,
    ExamResults,
    ExamSettings,
    PublicExamInfo,
    PublicQuestion,
    StartedExam,
    SubmitReceipt,
)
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

    async def results(self, job_id: uuid.UUID) -> ExamResults:
        job = await self._job(job_id)
        return build_results(job, await self.exams.attempts_for_job(job.id))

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


# ---------------------------------------------------------------- applicant side

GRACE = timedelta(seconds=30)  # network delay allowed after the timer ends

STATE_MESSAGES = {
    "not_open_yet": "The test has not opened yet.",
    "ready": "The test is open. You have one attempt only.",
    "in_progress": "Your attempt is in progress.",
    "submitted": "You have already submitted this test.",
    "expired": "The time to start this test has passed. Please contact the hiring team.",
    "time_over": "Your time for this test is over.",
}


def attempt_ends_at(attempt: ExamAttempt, exam: Exam) -> datetime:
    return attempt.started_at + timedelta(minutes=exam.duration_minutes)


def attempt_state(attempt: ExamAttempt, exam: Exam, job: Job, now: datetime) -> str:
    if attempt.submitted_at is not None:
        return "submitted"
    if attempt.started_at is not None:
        return "in_progress" if now <= attempt_ends_at(attempt, exam) + GRACE else "time_over"
    if job.mcq_starts_at is None or now < job.mcq_starts_at:
        return "not_open_yet"
    if now >= attempt.expires_at:
        return "expired"
    return "ready"


class ExamTakingService:
    """What an applicant can do with the personal link. Grading is done here, by code."""

    def __init__(self, exams: ExamRepository) -> None:
        self.exams = exams

    async def _context(self, token: str, *, lock: bool = False):
        context = await self.exams.attempt_context(hash_link_token(token), lock=lock) if len(token) <= 200 else None
        if context is None:
            # The same answer for a wrong token and an old one: nothing to learn by guessing.
            raise NotFoundError("This test link is not valid.")
        return context

    async def info(self, token: str, now: datetime | None = None) -> PublicExamInfo:
        now = now or datetime.now(UTC)
        attempt, exam, job, application = await self._context(token)
        state = attempt_state(attempt, exam, job, now)
        return PublicExamInfo(
            job_title=job.title,
            company=job.company,
            applicant_name=application.full_name,
            state=state,
            opens_at=job.mcq_starts_at,
            closes_at=attempt.expires_at,
            duration_minutes=exam.duration_minutes,
            total_questions=exam.total_questions,
            message=STATE_MESSAGES[state],
        )

    def _started_payload(
        self, attempt: ExamAttempt, exam: Exam, questions: list[ExamQuestion], now: datetime
    ) -> StartedExam:
        by_id = {str(q.id): q for q in questions}
        ends = attempt_ends_at(attempt, exam)
        return StartedExam(
            ends_at=ends,
            remaining_seconds=max(0, int((ends - now).total_seconds())),
            questions=[
                PublicQuestion(
                    id=qid,
                    text=by_id[qid].text,
                    options=[by_id[qid].options[i] for i in attempt.option_orders[qid]],
                )
                for qid in attempt.question_order
            ],
        )

    async def start(self, token: str, now: datetime | None = None) -> StartedExam:
        """Begin the attempt. Calling it again (a page refresh) returns the same questions and the same end time."""
        now = now or datetime.now(UTC)
        attempt, exam, job, _ = await self._context(token, lock=True)
        state = attempt_state(attempt, exam, job, now)
        if state not in ("ready", "in_progress"):
            raise ConflictError(STATE_MESSAGES[state])
        questions = list(await self.exams.selected_questions(exam.id))
        if state == "ready":
            order = [str(q.id) for q in questions]
            option_orders = {str(q.id): list(range(len(q.options))) for q in questions}
            if exam.shuffle:
                _random.shuffle(order)
                for perm in option_orders.values():
                    _random.shuffle(perm)
            attempt.started_at = now
            attempt.question_order = order
            attempt.option_orders = option_orders
            await self.exams.session.flush()
        return self._started_payload(attempt, exam, questions, now)

    async def submit(self, token: str, answers: dict[str, int], now: datetime | None = None) -> SubmitReceipt:
        """One submission only. After the time is over nothing is graded: the attempt is closed with 0."""
        now = now or datetime.now(UTC)
        attempt, exam, job, _ = await self._context(token, lock=True)
        state = attempt_state(attempt, exam, job, now)
        if state not in ("in_progress", "time_over"):
            raise ConflictError(
                "Start the test before submitting." if state in ("ready", "not_open_yet") else STATE_MESSAGES[state]
            )
        questions = {str(q.id): q for q in await self.exams.selected_questions(exam.id)}
        max_score = exam.total_questions * exam.marks_per_question
        on_time = state == "in_progress"

        saved: dict[str, int] = {}
        correct = 0
        if on_time:
            for qid in attempt.question_order:
                shown = answers.get(qid)
                perm = attempt.option_orders[qid]
                if isinstance(shown, int) and 0 <= shown < len(perm):
                    original = perm[shown]  # the position in the PDF, not on the screen
                    saved[qid] = original
                    correct += int(original == questions[qid].correct_index)
        score = correct * exam.marks_per_question
        percent = round(score * 100 / max_score, 1) if max_score else 0.0

        attempt.submitted_at = now
        attempt.answers = saved
        attempt.correct_count = correct
        attempt.score = score
        attempt.max_score = max_score
        attempt.percent = percent
        attempt.passed = percent >= job.mcq_pass_mark
        await self.exams.session.flush()
        return SubmitReceipt(
            on_time=on_time,
            message="Your answers were submitted. The hiring team will contact you."
            if on_time
            else "Your time was over, so your answers could not be counted.",
        )


def build_results(job: Job, rows) -> ExamResults:
    items = []
    for attempt, application in rows:
        if attempt.submitted_at is not None:
            state = "submitted"
        elif attempt.started_at is not None:
            state = "in_progress"
        else:
            state = "not_started"
        items.append(
            AttemptResult(
                application_id=application.id,
                applicant_name=application.full_name,
                applicant_email=application.email,
                state=state,
                started_at=attempt.started_at,
                submitted_at=attempt.submitted_at,
                score=attempt.score,
                max_score=attempt.max_score,
                percent=attempt.percent,
                passed=attempt.passed,
            )
        )
    return ExamResults(
        job_id=job.id,
        pass_mark=job.mcq_pass_mark,
        links_sent=len(items),
        submitted=sum(1 for i in items if i.state == "submitted"),
        passed=sum(1 for i in items if i.passed),
        items=items,
    )
