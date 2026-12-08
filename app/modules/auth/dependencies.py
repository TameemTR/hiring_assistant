import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import SessionDep
from app.modules.auth.models import User, UserRole
from app.modules.auth.repositories import UserRepository
from app.modules.auth.services import AuthService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
# Same scheme, but a missing token is allowed (used by sign-up).
optional_oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False
)


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


def get_auth_service(
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> AuthService:
    return AuthService(users)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> User:
    """Check the token, then read the user (and role) from the database."""
    user_id = decode_access_token(token)
    try:
        user = await users.get_by_id(uuid.UUID(user_id))
    except ValueError:
        raise UnauthorizedError("Invalid or expired token.") from None
    if user is None:
        raise UnauthorizedError("Invalid or expired token.")
    if not user.is_active:
        raise ForbiddenError("This account is disabled.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole):
    async def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError()
        return user

    return checker


AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
StaffUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.RECRUITER))]


async def require_registration_access(
    token: Annotated[str | None, Depends(optional_oauth2_scheme)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> None:
    """Anyone may sign up only if the setting says so. Otherwise only an admin."""
    if get_settings().ALLOW_PUBLIC_REGISTRATION:
        return
    if not token:
        raise UnauthorizedError("Public registration is closed. Log in as an admin.")
    user = await get_current_user(token, users)
    if user.role != UserRole.ADMIN:
        raise ForbiddenError("Only an admin can register new users.")
