from unittest.mock import MagicMock, patch

import pytest
from fastapi.responses import JSONResponse
from starlette.requests import Request

from core.config import settings
from middleware.cors import CORSMiddleware


def _request(path="/api/users", method="GET", headers=None):
    encoded = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": encoded,
        "client": ("198.51.100.10", 5000),
        "server": ("test", 80),
    }
    return Request(scope)


def _middleware():
    return CORSMiddleware(app=MagicMock())


async def _ok(request):
    return JSONResponse({"ok": True})


def _allowed_origin():
    return f"http://localhost:{settings.FRONTEND_PORT}"


@pytest.mark.asyncio
async def test_preflight_allows_configured_origin():
    origin = _allowed_origin()
    request = _request(
        method="OPTIONS",
        headers={"origin": origin, "access-control-request-headers": "X-Custom"},
    )

    response = await _middleware().dispatch(request, _ok)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "x-custom" in response.headers["access-control-allow-headers"]


@pytest.mark.asyncio
async def test_preflight_rejects_unknown_origin():
    request = _request(method="OPTIONS", headers={"origin": "http://evil.example"})

    response = await _middleware().dispatch(request, _ok)

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.asyncio
async def test_same_host_origin_is_allowed():
    request = _request(
        headers={"origin": "http://192.0.2.20", "host": "192.0.2.20"},
    )

    response = await _middleware().dispatch(request, _ok)

    assert response.headers["access-control-allow-origin"] == "http://192.0.2.20"


@pytest.mark.asyncio
async def test_whitelisted_path_allows_any_origin():
    middleware = _middleware()
    middleware.whitelist_paths = ["/open/"]
    request = _request("/open/file", headers={"origin": "http://evil.example"})

    response = await middleware.dispatch(request, _ok)

    assert response.headers["access-control-allow-origin"] == "http://evil.example"


@pytest.mark.asyncio
async def test_missing_origin_does_not_set_allow_origin():
    response = await _middleware().dispatch(_request(), _ok)

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_wildcard_host_and_exact_whitelist_path():
    middleware = _middleware()
    middleware.allowed_hosts = ["*"]
    middleware.generate_cors_origins()
    middleware.whitelist_paths = ["/exact"]

    assert "*" in middleware.cors_origins
    assert middleware.is_whitelist_path("/exact") is True
    assert middleware.is_whitelist_path("/other") is False


def test_ipv6_forwarded_host_matches_origin():
    middleware = _middleware()
    request = _request(headers={"x-forwarded-host": "[2001:db8::1]:443"})

    assert middleware._request_hostname(request) == "2001:db8::1"
    assert middleware._is_same_host_origin("http://[2001:db8::1]", request) is True


def test_allowed_origin_handles_empty_wildcard_and_bad_entry():
    middleware = _middleware()
    assert middleware.is_allowed_origin("") is False

    origin = _allowed_origin()
    middleware.cors_origins = ["*", origin]
    state = {"calls": 0}

    def flaky(value):
        state["calls"] += 1
        if state["calls"] > 1:
            raise ValueError("bad")
        return value.lower()

    with patch.object(middleware, "_normalize_origin", side_effect=flaky):
        assert middleware.is_allowed_origin(origin) is True


def test_normalize_origin_falls_back_when_parsing_fails():
    middleware = _middleware()
    with patch("middleware.cors.urlparse", side_effect=ValueError("bad")):
        assert middleware._normalize_origin("HTTP://Example.test") == "http://example.test"
        assert middleware._is_same_host_origin("http://example.test", _request()) is False
