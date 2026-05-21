import os

import pytest

# Baseline env so import-time settings access (e.g. auth cookie_secure) succeeds
# during collection. Per-test overrides are handled by the _clean_env fixture and
# by tests that set their own values via monkeypatch.
os.environ.setdefault("POSTGRES_HOST", "testhost")
os.environ.setdefault("POSTGRES_DB", "testdb")
os.environ.setdefault("POSTGRES_USER", "testuser")
os.environ.setdefault("POSTGRES_PASSWORD", "testpassword")
os.environ.setdefault("SECRET_KEY", "x" * 32)
os.environ.setdefault("CSRF_SECRET", "y" * 32)

from app.core.settings import get_settings  # noqa: E402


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
