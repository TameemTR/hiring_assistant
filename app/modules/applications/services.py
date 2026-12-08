import re
import uuid

from app.core.exceptions import NotFoundError
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.repositories import ApplicationRepository
from app.modules.applications.schemas import (
    ApplicationSearchResult,
    ApplicationSummary,
    EvaluationData,
    JobPipelineStats,
)

CV_EXCERPT_CHARS = 300

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"\+?\d[\d ()-]{7,}\d")


def redact_contacts(text: str) -> str:
    """Remove emails and phone numbers before CV text leaves the backend."""
    text = EMAIL_PATTERN.sub("[email removed]", text)
    # 9+ digits, so that year ranges like "2019 - 2023" stay.
    return PHONE_PATTERN.sub(
        lambda m: "[phone removed]" if sum(c.isdigit() for c in m[0]) >= 9 else m[0],
        text,
    )


class ApplicationService:
    def __init__(self, applications: ApplicationRepository) -> None:
        self.applications = applications

    async def search(
        self,
        *,
        job_title: str | None = None,
        status: ApplicationStatus | None = None,
        keyword: str | None = None,
        limit: int = 10,
    ) -> ApplicationSearchResult:
        rows, total = await self.applications.search(
            job_title=job_title, status=status, keyword=keyword, limit=limit
        )
        return ApplicationSearchResult(
            total=total,
            applications=[
                ApplicationSummary(
                    application_id=application.id,
                    applicant_name=application.full_name,
                    job_title=job.title,
                    company=job.company,
                    status=application.status.value,
                    cv_excerpt=redact_contacts(application.cv_text or "")[:CV_EXCERPT_CHARS],
                )
                for application, job in rows
            ],
        )

    async def pipeline_stats(
        self, *, job_title: str | None = None
    ) -> list[JobPipelineStats]:
        rows = await self.applications.count_by_job_and_status(job_title=job_title)
        stats: dict = {}
        for job, status, count in rows:
            item = stats.setdefault(
                job.id,
                JobPipelineStats(
                    job_id=job.id,
                    title=job.title,
                    company=job.company,
                    job_status=job.status.value,
                    min_applications=job.min_applications,
                    total_applications=0,
                    by_status={},
                ),
            )
            if status is not None:
                item.by_status[status.value] = count
                item.total_applications += count
        return list(stats.values())

    async def evaluation_data(self, application_id: uuid.UUID) -> EvaluationData:
        row = await self.applications.get_with_job(application_id)
        if row is None:
            raise NotFoundError("Application not found.")
        application, job = row
        cv_text = redact_contacts(application.cv_text or "(no CV text)")
        return EvaluationData(
            job_title=job.title,
            company=job.company,
            job_description=job.description,
            required_skills=job.required_skills,
            # the applicant must not be able to close the data block early
            cv_text=cv_text.replace("</cv_text>", ""),
        )
