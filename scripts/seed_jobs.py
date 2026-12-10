"""Load realistic demo jobs and applications. Safe to run more than once.

Run seed_users first (jobs need an admin as creator):
    uv run python -m scripts.seed_users
    uv run python -m scripts.seed_jobs
"""

import asyncio
import json
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.modules.applications.models import Application
from app.modules.auth.models import User, UserRole
from app.modules.jobs.models import Job

DATA_DIR = Path(__file__).parent / "data"

# The first demo data mixed three companies. The system serves one company, so older databases
# get those jobs moved to the one company. Does nothing on a fresh database.
DEMO_COMPANY = "Padma Software Ltd"
LEGACY_COMPANIES = ("Meghna Digital", "Surma Tech Agency")


async def main() -> None:
    jobs = json.loads((DATA_DIR / "jobs.json").read_text(encoding="utf-8"))
    applications = json.loads((DATA_DIR / "applications.json").read_text(encoding="utf-8"))
    settings = get_settings()

    async with SessionLocal() as session:
        admin_id = await session.scalar(
            select(User.id).where(
                User.email == settings.SEED_ADMIN_EMAIL, User.role == UserRole.ADMIN
            )
        )
        if admin_id is None:
            raise SystemExit("Admin not found. Run: uv run python -m scripts.seed_users")

        job_rows = [{**row, "created_by": admin_id} for row in jobs]
        already_there = select(Job.title).where(Job.company == DEMO_COMPANY)
        moved = (
            await session.execute(
                update(Job)
                .where(Job.company.in_(LEGACY_COMPANIES), Job.title.not_in(already_there))
                .values(company=DEMO_COMPANY)
                .returning(Job.title)
            )
        ).scalars().all()
        inserted_jobs = (
            await session.execute(
                insert(Job)
                .values(job_rows)
                .on_conflict_do_nothing(constraint="uq_job_company_title")
                .returning(Job.title)
            )
        ).scalars().all()

        job_ids = {
            title: job_id
            for title, job_id in (await session.execute(select(Job.title, Job.id))).all()
        }
        app_rows = []
        for row in applications:
            data = dict(row)
            data["job_id"] = job_ids[data.pop("job_title")]
            app_rows.append(data)
        inserted_apps = (
            await session.execute(
                insert(Application)
                .values(app_rows)
                .on_conflict_do_nothing(constraint="uq_application_job_email")
                .returning(Application.email)
            )
        ).scalars().all()
        await session.commit()

        total_jobs = await session.scalar(select(func.count()).select_from(Job))

    print(
        f"Moved {len(moved)} old demo jobs to {DEMO_COMPANY}. "
        f"Inserted {len(inserted_jobs)} new jobs and {len(inserted_apps)} new applications. "
        f"Total jobs: {total_jobs}."
    )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
