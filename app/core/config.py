from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    APP_NAME: str = "Hiring Assistant"
    DEBUG: bool = False

    # Database (no default password, app won't start without it)
    DB_HOST: str = "db"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: SecretStr
    DB_NAME: str = "hiring_assistant"
    DB_SCHEMA: str = "hiring_assistant"
    # Render gives one postgresql:// URL; if set it overrides the DB_* values
    DB_CONNECTION_STRING: SecretStr | None = None

    # Auth (no default secret either)
    JWT_SECRET_KEY: SecretStr
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    # False = only an admin can register users
    ALLOW_PUBLIC_REGISTRATION: bool = False

    # seconds between deadline checks, 0 = only at start
    DUE_WORK_INTERVAL_SECONDS: int = 300
    # used to build links in emails
    PUBLIC_BASE_URL: str = "http://localhost:8002"

    # Interviews
    HR_EMAIL: str = "recruiter@padmasoft.example.com"
    INTERVIEW_MINUTES: int = 30

    # LLM: "mock" needs no key, "openai" needs LLM_API_KEY
    LLM_PROVIDER: Literal["mock", "openai"] = "mock"
    LLM_API_KEY: SecretStr | None = None
    LLM_MODEL: str = "gpt-6-luna"
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_OUTPUT_TOKENS: int = 1000  # cost cap per call
    LLM_REASONING_EFFORT: Literal["none", "low", "medium", "high"] = "low"

    # RAG: "tei" = local embedding container (free)
    EMBEDDINGS_PROVIDER: Literal["tei", "openai"] = "tei"
    EMBEDDINGS_URL: str = "http://localhost:8090"
    EMBEDDINGS_MODEL: str = "BAAI/bge-small-en-v1.5"
    OPENAI_EMBEDDINGS_MODEL: str = "text-embedding-3-small"
    RAG_TOP_K: int = 3
    # below this score = "nothing found", empty = provider default
    RAG_MIN_SIMILARITY: float | None = None

    # Only used by scripts/seed_users.py
    SEED_ADMIN_EMAIL: str | None = None
    SEED_ADMIN_PASSWORD: SecretStr | None = None
    SEED_RECRUITER_EMAIL: str | None = None
    SEED_RECRUITER_PASSWORD: SecretStr | None = None

    @model_validator(mode="after")
    def _require_llm_key(self) -> "Settings":
        uses_openai = "openai" in (self.LLM_PROVIDER, self.EMBEDDINGS_PROVIDER)
        if uses_openai and not self.LLM_API_KEY:
            raise ValueError("LLM_API_KEY is required when a provider is openai")
        return self

    @property
    def min_similarity(self) -> float:
        if self.RAG_MIN_SIMILARITY is not None:
            return self.RAG_MIN_SIMILARITY
        # Score ranges differ between models.
        return 0.6 if self.EMBEDDINGS_PROVIDER == "tei" else 0.35

    @property
    def DATABASE_URL(self) -> URL:
        if self.DB_CONNECTION_STRING:
            url = make_url(self.DB_CONNECTION_STRING.get_secret_value())
            return url.set(drivername="postgresql+asyncpg")
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
