"""MCP over HTTP (/mcp). Only logged-in staff may use it, because it returns applicant data."""

from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.db.session import SessionLocal
from app.mcp_server.server import mcp
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import UserRole
from app.modules.auth.repositories import UserRepository

STAFF_ROLES = {UserRole.ADMIN, UserRole.RECRUITER}


class RequireStaffToken:
    """Check the JWT and read the role from the database before MCP sees the request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise UnauthorizedError("Not authenticated.")
        async with SessionLocal() as session:
            user = await get_current_user(token, UserRepository(session))
        if user.role not in STAFF_ROLES:
            raise ForbiddenError()
        await self.app(scope, receive, send)


mcp_http_app = RequireStaffToken(
    mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        # The default only accepts "localhost" as Host, which breaks a deployed server.
        # Every request needs a Bearer token (no cookies), so DNS rebinding cannot use it.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
)
