import os
from urllib.parse import urlparse

from core.config import settings


def database_name(url: str) -> str:
    return urlparse(url).path.lstrip("/").split("/")[0].split("?")[0]


def assert_safe_test_database() -> None:
    test_name = database_name(settings.DATABASE_URL_TEST)
    service_name = database_name(settings.DATABASE_URL)
    if "test" not in test_name.lower() or not test_name:
        raise RuntimeError("Refusing to create or drop tables outside the test database")
    # GitHub Actions uses one throwaway database for both URLs.
    if test_name == service_name and os.environ.get("CI", "").lower() not in {"true", "1"}:
        raise RuntimeError("Refusing to create or drop tables outside the test database")
