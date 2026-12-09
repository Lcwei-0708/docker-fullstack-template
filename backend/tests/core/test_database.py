from unittest.mock import AsyncMock, patch

import pytest

from core.database import init_db, make_async_url


class TestMakeAsyncUrl:
    def test_rewrites_mysql_scheme(self):
        assert (
            make_async_url("mysql://user:pass@localhost/app")
            == "mysql+aiomysql://user:pass@localhost/app"
        )

    def test_rewrites_pymysql_scheme(self):
        assert (
            make_async_url("mysql+pymysql://user:pass@localhost/app")
            == "mysql+aiomysql://user:pass@localhost/app"
        )

    def test_leaves_other_schemes_unchanged(self):
        url = "mysql+aiomysql://user:pass@localhost/app"
        assert make_async_url(url) == url
        assert make_async_url("sqlite+aiosqlite:///tmp.db") == "sqlite+aiosqlite:///tmp.db"


@pytest.mark.asyncio
async def test_init_db_completes():
    with patch("core.init_db.init_database", new_callable=AsyncMock) as init_database:
        await init_db()

    init_database.assert_awaited_once()


@pytest.mark.asyncio
async def test_init_db_reraises_failures():
    with patch(
        "core.init_db.init_database",
        new_callable=AsyncMock,
        side_effect=RuntimeError("db down"),
    ):
        with pytest.raises(RuntimeError, match="db down"):
            await init_db()
