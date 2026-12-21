from unittest.mock import MagicMock, patch

import pytest
from fastapi.responses import JSONResponse
from starlette.requests import Request

from core.config import settings
from middleware.cors import CORSMiddleware, build_cors_origins, parse_cors_origins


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
    return f"http://{settings.HOSTNAME}:{settings.FRONTEND_PORT}"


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
async def test_same_host_origin_is_rejected_without_env():
    request = _request(
        headers={"origin": "http://192.0.2.20", "host": "192.0.2.20"},
    )

    response = await _middleware().dispatch(request, _ok)

    assert "access-control-allow-origin" not in response.headers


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


def test_exact_whitelist_path():
    middleware = _middleware()
    middleware.whitelist_paths = ["/exact"]

    assert middleware.is_whitelist_path("/exact") is True
    assert middleware.is_whitelist_path("/other") is False


def test_allowed_origin_handles_empty_and_bad_entry():
    middleware = _middleware()
    assert middleware.is_allowed_origin("") is False

    origin = _allowed_origin()
    middleware.cors_origins = [origin]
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


def test_parse_cors_origins_accepts_urls_and_hosts():
    assert parse_cors_origins("") == []
    assert parse_cors_origins("https://app.example.com/, extra.test:4443") == [
        "https://app.example.com",
        "http://extra.test:4443",
        "https://extra.test:4443",
    ]


def test_cors_origins_from_settings():
    with patch.object(
        settings,
        "CORS_ORIGINS",
        "https://app.example.com, extra.test:4443",
    ):
        middleware = _middleware()

    assert middleware.is_allowed_origin("https://app.example.com") is True
    assert middleware.is_allowed_origin("http://extra.test:4443") is True
    assert middleware.is_allowed_origin("https://evil.example") is False


def test_default_origins_include_hostname():
    origins = build_cors_origins()
    assert f"http://{settings.HOSTNAME}:{settings.FRONTEND_PORT}" in origins
    assert f"https://{settings.HOSTNAME}:{settings.BACKEND_PORT}" in origins


def test_debug_mode_adds_localhost_aliases():
    with (
        patch.object(settings, "DEBUG_MODE", True),
        patch.object(settings, "HOSTNAME", "app.example.com"),
        patch.object(settings, "CORS_ORIGINS", ""),
    ):
        origins = build_cors_origins()

    assert f"http://localhost:{settings.FRONTEND_PORT}" in origins
    assert f"http://127.0.0.1:{settings.BACKEND_PORT}" in origins


def test_production_mode_skips_localhost_aliases():
    with (
        patch.object(settings, "DEBUG_MODE", False),
        patch.object(settings, "HOSTNAME", "app.example.com"),
        patch.object(settings, "CORS_ORIGINS", ""),
    ):
        middleware = _middleware()

    assert middleware.is_allowed_origin(f"https://app.example.com:{settings.FRONTEND_PORT}") is True
    assert middleware.is_allowed_origin(f"http://localhost:{settings.FRONTEND_PORT}") is False
    assert middleware.is_allowed_origin(f"http://127.0.0.1:{settings.FRONTEND_PORT}") is False
