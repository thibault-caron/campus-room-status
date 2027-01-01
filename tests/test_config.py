import pytest
from pydantic import ValidationError

from app.config import Settings


def make(**kwargs: object) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_defaults() -> None:
    settings = make()
    assert settings.google_provider == "mock"
    assert settings.campus_timezone == "Europe/Paris"
    assert settings.upcoming_threshold_minutes == 30
    assert settings.maintenance_keywords == ["maintenance"]
    assert settings.tz.key == "Europe/Paris"


def test_maintenance_keywords_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAINTENANCE_KEYWORDS", " maintenance, travaux ,,")
    assert make().maintenance_keywords == ["maintenance", "travaux"]


def test_empty_maintenance_keywords_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAINTENANCE_KEYWORDS", " , ")
    with pytest.raises(ValidationError):
        make()


def test_unknown_timezone_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown timezone"):
        make(campus_timezone="Mars/Olympus")


def test_google_provider_requires_credentials() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_SERVICE_ACCOUNT_FILE, GOOGLE_ADMIN_EMAIL"):
        make(google_provider="google")


def test_empty_credentials_are_reported_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", "")
    monkeypatch.setenv("GOOGLE_ADMIN_EMAIL", "")
    assert make().google_service_account_file is None
    with pytest.raises(ValidationError, match="GOOGLE_SERVICE_ACCOUNT_FILE, GOOGLE_ADMIN_EMAIL"):
        make(google_provider="google")


def test_google_provider_with_credentials() -> None:
    settings = make(
        google_provider="google",
        google_service_account_file="/secrets/sa.json",
        google_admin_email="admin@example.edu",
    )
    assert settings.google_customer_id == "my_customer"
