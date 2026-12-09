import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.applications.models import Application, ApplicationStatus
from app.modules.exams.models import Exam, ExamAttempt, ExamQuestion, ExamStatus
from app.modules.jobs.models import Job

# The personal link goes out this long before the MCQ starts.
LINK_LEAD = timedelta(hours=1)


class ExamRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_job(self, job_id: uuid.UUID) -> Exam | None:
        result = await self.session.execute(select(Exam).where(Exam.job_id == job_id))
        return result.scalar_one_or_none()

    async def add(self, exam: Exam) -> Exam:
        self.session.add(exam)
        await self.session.flush()
        return exam

    async def add_questions(self, questions: list[ExamQuestion]) -> None:
        self.session.add_all(questions)
        await self.session.flush()

    async def list_questions(self, exam_id: uuid.UUID) -> Sequence[ExamQuestion]:
        result = await self.session.execute(
            select(ExamQuestion).where(ExamQuestion.exam_id == exam_id).order_by(ExamQuestion.position)
        )
        return result.scalars().all()

    async def delete(self, exam: Exam) -> None:
        await self.session.delete(exam)  # questions go with it (ON DELETE CASCADE)
        await self.session.flush()

    # ---- personal links

    async def exams_needing_links(self, now: datetime) -> Sequence[tuple[Exam, Job]]:
        """Approved exams whose link time has come and whose start window has not closed."""
        window_end = Job.mcq_starts_at + func.make_interval(0, 0, 0, 0, 0, Exam.window_minutes)
        result = await self.session.execute(
            select(Exam, Job)
            .join(Job, Job.id == Exam.job_id)
            .where(
                Exam.status == ExamStatus.APPROVED,
                Job.mcq_starts_at.is_not(None),
                Job.mcq_starts_at - LINK_LEAD <= now,
                window_end > now,
            )
            .order_by(Job.mcq_starts_at, Job.id)
        )
        return [(exam, job) for exam, job in result.all()]

    async def waiting_applicants(self, job_id: uuid.UUID) -> Sequence[Application]:
        """Shortlisted applicants of this job who have no attempt (no link) yet."""
        has_attempt = select(ExamAttempt.id).where(ExamAttempt.application_id == Application.id)
        result = await self.session.execute(
            select(Application)
            .where(
                Application.job_id == job_id,
                Application.status == ApplicationStatus.SHORTLISTED,
                ~has_attempt.exists(),
            )
            .order_by(Application.created_at, Application.id)
        )
        return result.scalars().all()

    async def add_attempt_if_new(
        self,
        *,
        exam_id: uuid.UUID,
        application_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> bool:
        """One attempt per applicant: a second insert does nothing. True if a new row was created."""
        stmt = (
            pg_insert(ExamAttempt)
            .values(
                id=uuid.uuid4(),
                exam_id=exam_id,
                application_id=application_id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
            .on_conflict_do_nothing(index_elements=["application_id"])
            .returning(ExamAttempt.id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    # ---- applicant taking the exam

    async def attempt_context(
        self, token_hash: str, *, lock: bool = False
    ) -> tuple[ExamAttempt, Exam, Job, Application] | None:
        query = (
            select(ExamAttempt, Exam, Job, Application)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .join(Job, Job.id == Exam.job_id)
            .join(Application, Application.id == ExamAttempt.application_id)
            .where(ExamAttempt.token_hash == token_hash)
        )
        if lock:  # one start or submit at a time per attempt
            query = query.with_for_update(of=ExamAttempt)
        row = (await self.session.execute(query)).first()
        return None if row is None else (row[0], row[1], row[2], row[3])

    async def selected_questions(self, exam_id: uuid.UUID) -> Sequence[ExamQuestion]:
        result = await self.session.execute(
            select(ExamQuestion)
            .where(ExamQuestion.exam_id == exam_id, ExamQuestion.selected.is_(True))
            .order_by(ExamQuestion.position)
        )
        return result.scalars().all()

    async def attempts_for_job(self, job_id: uuid.UUID) -> Sequence[tuple[ExamAttempt, Application]]:
        result = await self.session.execute(
            select(ExamAttempt, Application)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .join(Application, Application.id == ExamAttempt.application_id)
            .where(Exam.job_id == job_id)
            .order_by(ExamAttempt.percent.desc().nulls_last(), Application.created_at, Application.id)
        )
        return [(a, app) for a, app in result.all()]
