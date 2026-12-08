from fastapi import FastAPI

from app.api import router as api_router
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers

app = FastAPI(title=get_settings().APP_NAME)

register_exception_handlers(app)
app.include_router(api_router)
