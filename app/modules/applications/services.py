from app.modules.applications.models import ApplicationStatus
from app.modules.applications.repositories import ApplicationRepository
from app.modules.applications.schemas import (
    ApplicationSearchResult,
    ApplicationSummary,
    JobPipelineStats,
)

CV_EXCERPT_CHARS = 300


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
                    cv_excerpt=(application.cv_text or "")[:CV_EXCERPT_CHARS],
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
