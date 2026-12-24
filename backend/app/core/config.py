from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    cors_origins: list[str] = ["http://localhost:5173"]
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "athletix"
    chroma_url: str = "http://localhost:8001"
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
