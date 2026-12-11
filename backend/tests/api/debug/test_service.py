from unittest.mock import AsyncMock, patch

import pytest

from api.debug.services import clear_blocked_ips, get_ip_debug_info
from utils.custom_exception import ServerException


class _Headers(dict):
    def get(self, key, default=None):
        return super().get(key, default)


class _Client:
    host = "10.0.0.8"


class _Request:
    client = _Client()
    headers = _Headers({"x-forwarded-for": "203.0.113.9", "x-real-ip": "203.0.113.5"})


@pytest.mark.asyncio
async def test_get_ip_debug_info_reads_headers():
    info = await get_ip_debug_info(_Request())

    assert info.client_host == "10.0.0.8"
    assert info.x_forwarded_for == "203.0.113.9"
    assert info.x_real_ip == "203.0.113.5"
    assert info.detected_real_ip == "203.0.113.5"


@pytest.mark.asyncio
async def test_get_ip_debug_info_wraps_errors():
    with patch("api.debug.services.get_real_ip", side_effect=RuntimeError("bad request")):
        with pytest.raises(ServerException, match="Failed to get IP debug info"):
            await get_ip_debug_info(_Request())


@pytest.mark.asyncio
async def test_clear_blocked_ips_deletes_block_keys():
    redis = AsyncMock()
    redis.keys.return_value = ["block:1.1.1.1", "block:api:1.1.1.1:/api/auth/login"]

    with patch("api.debug.services.aioredis.from_url", new_callable=AsyncMock, return_value=redis):
        result = await clear_blocked_ips()

    assert result.count == 2
    assert result.cleared_ips == ["1.1.1.1", "api:1.1.1.1:/api/auth/login"]
    assert redis.delete.await_count == 2


@pytest.mark.asyncio
async def test_clear_blocked_ips_empty():
    redis = AsyncMock()
    redis.keys.return_value = []

    with patch("api.debug.services.aioredis.from_url", new_callable=AsyncMock, return_value=redis):
        result = await clear_blocked_ips()

    assert result.count == 0
    assert result.cleared_ips == []
    redis.delete.assert_not_called()


@pytest.mark.asyncio
async def test_clear_blocked_ips_wraps_connection_error():
    with patch(
        "api.debug.services.aioredis.from_url",
        new_callable=AsyncMock,
        side_effect=ConnectionError("down"),
    ):
        with pytest.raises(ServerException, match="Failed to clear blocked IPs"):
            await clear_blocked_ips()
