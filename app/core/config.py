from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    APP_NAME: str = "Hiring Assistant"
    DEBUG: bool = False

    # Database (no default password: the app refuses to start without it)
    DB_HOST: str = "db"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: SecretStr
    DB_NAME: str = "hiring_assistant"
    DB_SCHEMA: str = "hiring_assistant"

    # Auth (no default secret: the app refuses to start without it)
    JWT_SECRET_KEY: SecretStr
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # LLM. "mock" needs no key (development/tests); "openai" needs LLM_API_KEY.
    LLM_PROVIDER: Literal["mock", "openai"] = "mock"
    LLM_API_KEY: SecretStr | None = None
    LLM_MODEL: str = "gpt-6-luna"
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_OUTPUT_TOKENS: int = 1000  # cost cap per call
    LLM_REASONING_EFFORT: Literal["none", "low", "medium", "high"] = "low"

    # Only used by scripts/seed_users.py
    SEED_ADMIN_EMAIL: str | None = None
    SEED_ADMIN_PASSWORD: SecretStr | None = None
    SEED_RECRUITER_EMAIL: str | None = None
    SEED_RECRUITER_PASSWORD: SecretStr | None = None

    @model_validator(mode="after")
    def _require_llm_key(self) -> "Settings":
        if self.LLM_PROVIDER == "openai" and not self.LLM_API_KEY:
            raise ValueError("LLM_API_KEY is required when LLM_PROVIDER=openai")
        return self

    @property
    def DATABASE_URL(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
