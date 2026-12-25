import secrets
from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    app_version: str = "7.0.0"
    cors_origins: list[str] = ["http://localhost:5173"]
    frontend_base_url: str = "http://localhost:5173"
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "athletix"
    chroma_url: str = "http://localhost:8001"
    embedding_model: str = "nomic-embed-text"
    retrieval_count: int = 4
    retrieval_max_distance: float = 0.5
    kb_admin_token: str = ""
    kb_admin_user: str = "admin"
    kb_admin_tokens: str = ""
    admin_registration_token: str = ""
    chunk_size: int = 1200
    chunk_overlap: int = 200
    embedding_cache_path: str = "embedding_cache.sqlite3"
    enable_ingestion_worker: bool = True
    ingestion_poll_interval_seconds: float = 2.0
    ingestion_lease_seconds: int = 120
    ingestion_heartbeat_seconds: int = 30
    ingestion_shutdown_grace_seconds: float = 15.0
    ingestion_max_retries: int = 3
    ingestion_retry_base_seconds: float = 5.0
    ingestion_max_file_bytes: int = 10_000_000
    ai_primary_provider: str = "gemini"
    ai_fallback_providers: str = "groq,ollama"
    gemini_api_key: str = ""
    gemini_model: str = ""
    groq_api_key: str = ""
    groq_model: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    ai_timeout_seconds: float = 30
    ai_max_retries: int = 1
    ai_max_output_tokens: int = 2048

    # Stage 2 Authentication & Security settings
    jwt_secret_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    require_email_verification: bool = True
    email_verification_hours: int = 24
    password_reset_minutes: int = 60
    invitation_expiry_days: int = 7
    enable_account_deletion_worker: bool = True
    account_deletion_poll_interval_seconds: float = 30.0
    account_deletion_grace_days: int = 30
    export_storage_dir: str = "private_exports"
    video_storage_dir: str = "private_videos"
    enable_video_worker: bool = False
    video_worker_poll_interval_seconds: float = 2.0
    video_worker_lease_seconds: int = 120
    video_max_retries: int = 2
    export_ttl_hours: int = 24
    enable_export_worker: bool = True
    export_poll_interval_seconds: float = 5.0
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    login_max_attempts: int = 5
    login_lockout_seconds: int = 300
    email_provider: str = "console"  # "console" | "smtp" | "file" (development/test only)
    email_outbox_path: str = "email_outbox.jsonl"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@athletix.local"

    @model_validator(mode="after")
    def validate_all(self):
        if not (200 <= self.chunk_size <= 8000 and 0 <= self.chunk_overlap < self.chunk_size):
            raise ValueError("CHUNK_SIZE must be 200-8000 and CHUNK_OVERLAP smaller than it")
        if self.ingestion_heartbeat_seconds >= self.ingestion_lease_seconds:
            raise ValueError("INGESTION_HEARTBEAT_SECONDS must be smaller than INGESTION_LEASE_SECONDS")
        if self.ingestion_shutdown_grace_seconds < 0:
            raise ValueError("INGESTION_SHUTDOWN_GRACE_SECONDS must be non-negative")
        if not self.jwt_secret_key:
            if self.app_env == "development":
                self.jwt_secret_key = secrets.token_urlsafe(48)
            else:
                raise ValueError("JWT_SECRET_KEY must be set in non-development environments")
        elif self.app_env != "development" and len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters in non-development environments")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
