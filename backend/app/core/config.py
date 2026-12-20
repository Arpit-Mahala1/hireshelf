"""Application settings, read from environment variables (and backend/.env locally)."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./hireshelf.db"

    # No default on purpose: the app must not start with a guessable signing key.
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=60, ge=1, le=1440)

    cors_origins: str = "http://localhost:5173"
    trusted_proxy_count: int = Field(default=0, ge=0, le=5)

    # Argon2id cost. Defaults follow the library's recommended profile; tests lower them.
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 4

    max_page_size: int = 50
    default_page_size: int = 20
    shortlist_size: int = 1000
    max_body_bytes: int = 100_000

    cache_ttl_seconds: int = 60
    skills_cache_ttl_seconds: int = 600
    cache_max_entries: int = 512

    rate_limit_enabled: bool = True
    auth_rate_limit: str = "10/minute"
    search_rate_limit: str = "60/minute"
    message_rate_limit: str = "20/minute"  # applications and messages, per user
    login_failures_per_account: int = 8
    login_lockout_seconds: int = 900

    @field_validator("jwt_secret")
    @classmethod
    def secret_is_long_enough(cls, value: str) -> str:
        if len(value) < MIN_SECRET_LENGTH:
            raise ValueError(f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters")
        return value

    @field_validator("cors_origins")
    @classmethod
    def origins_are_explicit(cls, value: str) -> str:
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list exact origins, not wildcards")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
