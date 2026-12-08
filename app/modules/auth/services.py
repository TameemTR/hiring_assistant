from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import User, UserRole
from app.modules.auth.repositories import UserRepository
from app.modules.auth.schemas import RegisterRequest, TokenResponse


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def register(self, data: RegisterRequest) -> User:
        email = data.email.lower()
        if await self.users.get_by_email(email):
            raise ConflictError("A user with this email already exists.")
        # Public registration can never create an admin (admins come from the seed script).
        user = User(
            email=email,
            full_name=data.full_name.strip(),
            hashed_password=hash_password(data.password),
            role=UserRole.RECRUITER,
        )
        return await self.users.create(user)

    async def login(self, email: str, password: str) -> TokenResponse:
        user = await self.users.get_by_email(email.lower())
        # Same error and same work for a wrong email and a wrong password.
        hashed = user.hashed_password if user else DUMMY_HASH
        password_ok = verify_password(password, hashed)
        if user is None or not password_ok or not user.is_active:
            raise UnauthorizedError("Incorrect email or password.")
        token, expires_in = create_access_token(str(user.id))
        return TokenResponse(access_token=token, expires_in=expires_in)
