import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.responses import JSONResponse

from middleware.rate_limiter import RateLimiterMiddleware


def _request(path="/api/users", method="GET"):
    request = MagicMock()
    request.url.path = path
    request.method = method
    request.headers = {"x-real-ip": "198.51.100.10"}
    request.client.host = "198.51.100.10"
    return request


def _middleware():
    return RateLimiterMiddleware(app=MagicMock())


async def _ok(request):
    return JSONResponse({"ok": True})


@pytest.mark.asyncio
async def test_skip_path_does_not_use_redis():
    with patch("middleware.rate_limiter.get_redis") as get_redis:
        response = await _middleware().dispatch(_request("/healthz"), _ok)

    assert response.status_code == 200
    get_redis.assert_not_called()


@pytest.mark.asyncio
async def test_options_skips_rate_limit():
    with patch("middleware.rate_limiter.get_redis") as get_redis:
        response = await _middleware().dispatch(_request(method="OPTIONS"), _ok)

    assert response.status_code == 200
    get_redis.assert_not_called()


@pytest.mark.asyncio
async def test_missing_redis_skips_rate_limit():
    with patch("middleware.rate_limiter.get_redis", return_value=None):
        response = await _middleware().dispatch(_request(), _ok)

    assert response.status_code == 200
    assert json.loads(response.body) == {"ok": True}


@pytest.mark.asyncio
async def test_whitelisted_ip_skips_rate_limit():
    middleware = _middleware()
    middleware.whitelist_ips = {"198.51.100.10"}

    with patch("middleware.rate_limiter.get_redis") as get_redis:
        response = await middleware.dispatch(_request(), _ok)

    assert response.status_code == 200
    get_redis.assert_not_called()


@pytest.mark.asyncio
async def test_blocked_ip_returns_429():
    redis = AsyncMock()
    redis.get.return_value = "1"

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/token"), _ok)

    body = json.loads(response.body)
    assert response.status_code == 429
    assert body["code"] == 429
    assert body["message"] == "Too many requests. Try again later."
    redis.incr.assert_not_called()


@pytest.mark.asyncio
async def test_reaching_limit_blocks_and_returns_429():
    redis = AsyncMock()
    redis.get.return_value = None
    redis.incr.return_value = 60

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/token"), _ok)

    body = json.loads(response.body)
    assert response.status_code == 429
    assert body["message"] == "Too many requests. Try again later."
    redis.set.assert_awaited()
    redis.delete.assert_awaited()


@pytest.mark.asyncio
async def test_default_limit_expires_the_first_failure():
    redis = AsyncMock()
    redis.get.return_value = None
    redis.incr.return_value = 1

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/users"), _ok)

    assert response.status_code == 200
    redis.expire.assert_awaited()
    redis.set.assert_not_called()


@pytest.mark.asyncio
async def test_disabled_limit_skips_counting():
    middleware = _middleware()
    middleware.endpoint_rate_limits["/api/open"] = {"limit": None}
    redis = AsyncMock()

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await middleware.dispatch(_request("/api/open"), _ok)

    assert response.status_code == 200
    redis.get.assert_not_called()


@pytest.mark.asyncio
async def test_login_failure_is_counted():
    redis = AsyncMock()
    redis.get.return_value = None
    redis.incr.return_value = 1

    async def denied(request):
        return JSONResponse({"ok": False}, status_code=401)

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/login", "POST"), denied)

    assert response.status_code == 401
    redis.incr.assert_awaited()
    redis.expire.assert_awaited()


@pytest.mark.asyncio
async def test_counter_error_still_returns_response():
    redis = AsyncMock()
    redis.get.return_value = None
    redis.incr.side_effect = RuntimeError("redis")

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/token"), _ok)

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_clear_count_error_still_returns_response():
    redis = AsyncMock()
    redis.get.return_value = None
    redis.delete.side_effect = RuntimeError("redis")

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/login", "POST"), _ok)

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_ip_lookup_error_still_calls_next():
    with (
        patch("middleware.rate_limiter.get_real_ip", side_effect=RuntimeError("ip")),
        patch("middleware.rate_limiter.get_redis") as get_redis,
    ):
        response = await _middleware().dispatch(_request(), _ok)

    assert response.status_code == 200
    get_redis.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_limit_returns_downstream_response():
    middleware = _middleware()
    middleware.endpoint_rate_limits["/api/broken"] = {
        "limit": 1,
        "status_codes": None,
        "clear_on_success": False,
    }
    redis = AsyncMock()
    redis.get.return_value = None

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await middleware.dispatch(_request("/api/broken"), _ok)

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_login_success_clears_failure_count():
    redis = AsyncMock()
    redis.get.return_value = None

    with patch("middleware.rate_limiter.get_redis", return_value=redis):
        response = await _middleware().dispatch(_request("/api/auth/login", "POST"), _ok)

    assert response.status_code == 200
    redis.incr.assert_not_called()
    redis.delete.assert_awaited_once()
