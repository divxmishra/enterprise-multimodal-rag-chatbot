from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Enterprise Multimodal RAG Chatbot"
    APP_ENV: str = "development"  # development | test | production
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str

    # Spec names first; the old names are still accepted so existing .env files keep working.
    CORS_ORIGINS: str = Field(
        default="http://localhost:8000",
        validation_alias=AliasChoices("CORS_ORIGINS", "ALLOWED_ORIGINS"),
    )

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=15,
        validation_alias=AliasChoices("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "ACCESS_TOKEN_EXPIRE_MINUTES"),
    )
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7,
        validation_alias=AliasChoices("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "REFRESH_TOKEN_EXPIRE_DAYS"),
    )

    # Rate limiting (in-process; fine for a single web instance)
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 5
    REGISTER_RATE_LIMIT_PER_HOUR: int = 10
    DEMO_RATE_LIMIT_PER_MINUTE: int = 10

    # Public "Explore" demo account
    DEMO_ENABLED: bool = True

    # Gemini (OCR, transcription, embeddings, reranking, answers). Key only via env / Render dashboard.
    GEMINI_API_KEY: str = ""
    GEMINI_API_BASE: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_CHAT_MODEL: str = Field(
        default="gemini-flash-latest", validation_alias=AliasChoices("GEMINI_CHAT_MODEL", "GEMINI_MODEL")
    )
    # Tried in order when the chat model is overloaded (503), rate limited (429) or unavailable (404).
    GEMINI_FALLBACK_MODELS: str = "gemini-flash-lite-latest,gemini-2.5-flash,gemini-2.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    # Must match the vector column created by the migrations (768).
    EMBEDDING_DIMENSIONS: int = 768
    # Files larger than this cannot be sent inline to Gemini (OCR/transcription).
    GEMINI_INLINE_MAX_MB: int = 18
    RERANK_ENABLED: bool = True

    UPLOAD_MAX_SIZE_MB: int = Field(
        default=25,
        validation_alias=AliasChoices("UPLOAD_MAX_SIZE_MB", "MAX_UPLOAD_SIZE_MB"),
    )
    UPLOAD_RATE_LIMIT_PER_MINUTE: int = 10
    CHAT_RATE_LIMIT_PER_MINUTE: int = 15

    # Private object storage (any S3-compatible provider: Backblaze B2, Cloudflare R2, AWS S3).
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_BUCKET: str = ""
    S3_REGION: str = "us-east-1"
    # Development/test only: used when no S3 bucket is configured. Never used in production.
    LOCAL_STORAGE_DIR: str = "/tmp/rag-uploads"

    # In-process background worker (Render free tier has no separate workers).
    WORKER_ENABLED: bool = True
    WORKER_POLL_SECONDS: float = 5.0
    JOB_MAX_ATTEMPTS: int = 3
    JOB_STALE_MINUTES: int = 15

    CHUNK_SIZE: int = 1200
    CHUNK_OVERLAP: int = 200

    # Set automatically by Render, e.g. https://my-app.onrender.com
    RENDER_EXTERNAL_URL: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.RENDER_EXTERNAL_URL:
            origins.append(self.RENDER_EXTERNAL_URL.rstrip("/"))
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
