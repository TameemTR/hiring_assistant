from fastapi import FastAPI

from app.api import router as api_router
from app.core.config import get_settings

app = FastAPI(title=get_settings().APP_NAME)

app.include_router(api_router)
