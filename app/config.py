from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения. Все секреты приходят из переменных окружения."""

    app_name: str = "Спектр"
    environment: str = "development"
    database_url: str = "sqlite:///./spektr-dev.db"

    answer_key_pepper: str = Field(min_length=16)
    session_ttl_hours: int = 168
    session_cookie_name: str = "spektr_session"
    cookie_secure: bool = False

    log_file: str = "logs/answers.log"
    cors_origins: str = ""

    seed_admin_password: str | None = None
    seed_admin_group: str = "ADMIN"
    seed_admin_list: int = 1

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
