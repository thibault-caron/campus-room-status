"""Application settings, read from environment variables and an optional `.env` file.

Every variable is documented in `.env.example`. Decisions behind the defaults are in
`_Docs/Subject synthesis/08-open-questions.md`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from limits import parse_many
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application --------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_prefix: str = "/api/v1"

    # --- Business rules -----------------------------------------------------
    campus_timezone: str = "Europe/Paris"
    upcoming_threshold_minutes: int = Field(default=30, ge=1)
    maintenance_keywords: Annotated[list[str], NoDecode] = ["maintenance"]
    schedule_max_days: int = Field(default=31, ge=1)

    # --- Cache --------------------------------------------------------------
    cache_rooms_ttl: int = Field(default=3600, ge=60, description="seconds")
    cache_events_ttl: int = Field(default=120, ge=10, description="seconds")
    cache_retry_delay: int = Field(default=30, ge=1, description="seconds")

    # --- Rate limiting ------------------------------------------------------
    rate_limit: str = "100/minute"

    # --- CORS ---------------------------------------------------------------
    cors_origins: Annotated[list[str], NoDecode] = ["*"]

    # --- Data provider ------------------------------------------------------
    google_provider: Literal["mock", "google"] = "mock"

    # Google Workspace (only used when google_provider == "google")
    google_service_account_file: Path | None = None
    google_admin_email: str | None = None
    google_customer_id: str = "my_customer"

    # Mock provider: simulate Google outages (degraded-mode demo)
    mock_fail_admin: bool = False
    mock_fail_calendar: bool = False
    # Expose PUT /mock/outage to start/stop an outage while running
    mock_controls: bool = False

    @field_validator("campus_timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value

    @field_validator("rate_limit")
    @classmethod
    def _valid_rate_limit(cls, value: str) -> str:
        try:
            parse_many(value)
        except ValueError as exc:
            raise ValueError(f"invalid rate limit {value!r}, expected e.g. '100/minute'") from exc
        return value

    @field_validator("google_service_account_file", mode="before")
    @classmethod
    def _empty_path_is_missing(cls, value: object) -> object:
        """`GOOGLE_SERVICE_ACCOUNT_FILE=` would otherwise become `Path(".")`."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Comma-separated; empty disables CORS. Browsers send origins without trailing slash."""
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value

    @field_validator("maintenance_keywords", mode="before")
    @classmethod
    def _split_keywords(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.split(",")
        if isinstance(value, list):
            keywords = [str(k).strip() for k in value if str(k).strip()]
            if not keywords:
                raise ValueError("at least one maintenance keyword is required")
            return keywords
        return value

    @model_validator(mode="after")
    def _google_credentials_required(self) -> "Settings":
        if self.google_provider == "google":
            missing = [
                name
                for name, val in (
                    ("GOOGLE_SERVICE_ACCOUNT_FILE", self.google_service_account_file),
                    ("GOOGLE_ADMIN_EMAIL", self.google_admin_email),
                )
                if not val
            ]
            if missing:
                raise ValueError(f"GOOGLE_PROVIDER=google requires {', '.join(missing)}")
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.campus_timezone)


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings (overridable in tests via `app.dependency_overrides`)."""
    return Settings()
