from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.routing import Route

from app.api import router as api_router
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers
from app.mcp_server.http import mcp_http_app
from app.mcp_server.server import mcp


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        yield


app = FastAPI(title=get_settings().APP_NAME, lifespan=lifespan)

register_exception_handlers(app)
app.include_router(api_router)
app.router.routes.append(Route("/mcp", endpoint=mcp_http_app))
