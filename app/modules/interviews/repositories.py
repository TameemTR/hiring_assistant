import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.applications.models import Application, ApplicationStatus
from app.modules.exams.models import Exam, ExamAttempt
from app.modules.interviews.models import Interview, TermsAcceptance
from app.modules.jobs.models import Job


class InterviewRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def passed_applications(self, job_id: uuid.UUID) -> Sequence[Application]:
        """Applicants of this job who submitted the MCQ and reached the pass mark, best score first."""
        result = await self.session.execute(
            select(Application)
            .join(ExamAttempt, ExamAttempt.application_id == Application.id)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .where(
                Exam.job_id == job_id,
                ExamAttempt.submitted_at.is_not(None),
                ExamAttempt.passed.is_(True),
                Application.status.in_([ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW_SCHEDULED]),
            )
            .order_by(ExamAttempt.percent.desc(), Application.created_at, Application.id)
        )
        return result.scalars().all()

    async def existing_for(self, application_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        result = await self.session.execute(
            select(Interview.application_id).where(Interview.application_id.in_(application_ids))
        )
        return set(result.scalars().all())

    async def busy_slots(self, after: datetime) -> list[tuple[datetime, datetime]]:
        """Slots already given to interviews (of every job: HR has one calendar)."""
        result = await self.session.execute(
            select(Interview.scheduled_at, Interview.ends_at).where(Interview.ends_at > after)
        )
        return [(start, end) for start, end in result.all()]

    async def due_for_link(self, now: datetime, horizon: datetime) -> Sequence[tuple[Interview, Application, Job]]:
        """Interviews that start before `horizon`, have not ended and have not had their Meet link sent.
        Rows are locked (skip locked), so two runs at the same time never pick the same interview."""
        result = await self.session.execute(
            select(Interview, Application, Job)
            .join(Application, Application.id == Interview.application_id)
            .join(Job, Job.id == Interview.job_id)
            .where(
                Interview.link_sent_at.is_(None),
                Interview.scheduled_at <= horizon,
                Interview.ends_at > now,
            )
            .order_by(Interview.scheduled_at)
            .with_for_update(of=Interview, skip_locked=True)
        )
        return [(i, a, j) for i, a, j in result.all()]

    async def get_for_update(self, interview_id: uuid.UUID) -> tuple[Interview, Application] | None:
        """One interview with its applicant, row locked so two people cannot save at the same moment."""
        result = await self.session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .where(Interview.id == interview_id)
            .with_for_update(of=Interview)
        )
        row = result.first()
        return (row[0], row[1]) if row else None

    async def add_terms(self, terms: TermsAcceptance) -> TermsAcceptance:
        self.session.add(terms)
        await self.session.flush()
        return terms

    async def terms_for(self, application_ids: list[uuid.UUID]) -> dict[uuid.UUID, TermsAcceptance]:
        if not application_ids:
            return {}
        result = await self.session.execute(
            select(TermsAcceptance).where(TermsAcceptance.application_id.in_(application_ids))
        )
        return {t.application_id: t for t in result.scalars().all()}

    async def terms_context(
        self, token_hash: str, *, lock: bool = False
    ) -> tuple[TermsAcceptance, Application, Job] | None:
        stmt = (
            select(TermsAcceptance, Application, Job)
            .join(Application, Application.id == TermsAcceptance.application_id)
            .join(Job, Job.id == Application.job_id)
            .where(TermsAcceptance.token_hash == token_hash)
        )
        if lock:
            stmt = stmt.with_for_update(of=TermsAcceptance)
        row = (await self.session.execute(stmt)).first()
        return (row[0], row[1], row[2]) if row else None

    async def add(self, interview: Interview) -> Interview:
        self.session.add(interview)
        await self.session.flush()
        return interview

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[tuple[Interview, Application]]:
        result = await self.session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .where(Interview.job_id == job_id)
            .order_by(Interview.scheduled_at)
        )
        return [(i, a) for i, a in result.all()]
