import pytest

from app.core.settings import get_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Ensure tests don't accidentally read the developer's real .env."""
    for var in [
        "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB",
        "POSTGRES_USER", "POSTGRES_PASSWORD",
        "REDIS_HOST", "REDIS_PORT", "REDIS_DB",
        "SECRET_KEY", "CSRF_SECRET",
        "LOG_LEVEL", "ENVIRONMENT",
    ]:
        monkeypatch.delenv(var, raising=False)
    yield
    get_settings.cache_clear()
