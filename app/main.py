from fastapi import FastAPI
from app.core.config import settings
from app.api import router as health_routers

app = FastAPI(title=settings.APP_NAME)

app.include_router(health_routers)
