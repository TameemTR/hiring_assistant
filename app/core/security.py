import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_password_hash = PasswordHash.recommended()

# Used to spend the same time on a login for an unknown email as for a wrong password.
DUMMY_HASH = _password_hash.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return _password_hash.verify(password, hashed_password)


def new_link_token() -> str:
    """A long random token for a personal link (cannot be guessed)."""
    return secrets.token_urlsafe(32)


def hash_link_token(token: str) -> str:
    """Only this hash is stored, so a leaked database does not leak working links."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(subject: str) -> tuple[str, int]:
    """Return (token, expires_in_seconds). The token holds only the user id."""
    settings = get_settings()
    expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    now = datetime.now(UTC)
    payload = {"sub": subject, "iat": now, "exp": now + expires_delta}
    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> str:
    """Return the user id from a valid token, or raise UnauthorizedError."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY.get_secret_value(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        raise UnauthorizedError("Invalid or expired token.") from None
    return payload["sub"]
