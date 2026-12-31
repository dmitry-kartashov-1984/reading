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

    # Кеш: при пустом REDIS_URL используется локальный TTL-кеш процесса.
    redis_url: str = ""
    cache_ttl_seconds: int = Field(default=300, ge=1)
    cache_max_entries: int = Field(default=2000, ge=1)

    # Очередь: outbox-события обрабатываются воркером; inline удобен для тестов.
    outbox_inline: bool = True
    outbox_poll_seconds: float = Field(default=2.0, gt=0)
    outbox_max_attempts: int = Field(default=5, ge=1)

    # Цели SLO для API.
    slo_availability_target: float = Field(default=99.9, gt=0, le=100)
    slo_latency_p99_ms: float = Field(default=300.0, gt=0)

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
