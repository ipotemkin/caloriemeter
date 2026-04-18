"""Application configuration from environment."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Load settings from .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    proxyapi_api_key: str = ""
    openai_model_vision: str = "gpt-4o-mini"
    openai_model_reasoning: str = "gpt-4o-mini"
    app_env: str = "dev"
    database_url: str = "sqlite:///./data/app.db"
    openai_base_url: str = "https://openai.api.proxyapi.ru/v1"
    home_cooking_overhead: float = 0.10


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""

    return Settings()
