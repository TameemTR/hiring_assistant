from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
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

# Simple web UI served by the same app, so the page and the API share one address.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
