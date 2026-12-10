"""Create the demo admin and recruiter from .env. Safe to run more than once."""

import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.modules.auth.models import User, UserRole


async def main() -> None:
    settings = get_settings()
    if not (settings.SEED_ADMIN_EMAIL and settings.SEED_ADMIN_PASSWORD):
        raise SystemExit("Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD in .env first.")

    wanted = [
        (settings.SEED_ADMIN_EMAIL, settings.SEED_ADMIN_PASSWORD, "Tameem Rahman", UserRole.ADMIN)
    ]
    if settings.SEED_RECRUITER_EMAIL and settings.SEED_RECRUITER_PASSWORD:
        wanted.append(
            (
                settings.SEED_RECRUITER_EMAIL,
                settings.SEED_RECRUITER_PASSWORD,
                "Rafiq Hasan",
                UserRole.RECRUITER,
            )
        )

    created = 0
    async with SessionLocal() as session:
        for email, password, full_name, role in wanted:
            exists = await session.scalar(select(User).where(User.email == email))
            if exists is None:
                session.add(
                    User(
                        email=email,
                        full_name=full_name,
                        hashed_password=hash_password(password.get_secret_value()),
                        role=role,
                    )
                )
                created += 1
            elif exists.full_name != full_name:
                # Only the display name is kept in sync. Passwords are never changed here.
                exists.full_name = full_name
        await session.commit()

    print(f"Created {created} new users.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
