import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.exams.models import Exam, ExamQuestion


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
