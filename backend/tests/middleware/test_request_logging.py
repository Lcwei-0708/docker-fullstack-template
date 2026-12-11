import logging
from unittest.mock import patch

import pytest
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse

from middleware.request_logging import RequestLoggingMiddleware


def _request(method="GET", path="/api/users", body=b"", headers=None, query=b""):
    encoded = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query,
        "headers": encoded,
        "client": ("198.51.100.10", 5000),
        "server": ("test", 80),
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def _middleware():
    return RequestLoggingMiddleware(app=None)


async def _json(request):
    async def chunks():
        yield b'{"ok":true}'

    return StreamingResponse(chunks(), media_type="application/json")


@pytest.mark.asyncio
async def test_skip_path_is_not_logged(caplog):
    with caplog.at_level(logging.INFO, logger="api_logger"):
        response = await _middleware().dispatch(_request(path="/healthz"), _json)

    assert response.status_code == 200
    assert "API Request" not in caplog.text


@pytest.mark.asyncio
async def test_request_and_response_are_logged(caplog):
    with caplog.at_level(logging.INFO, logger="api_logger"):
        response = await _middleware().dispatch(_request(), _json)

    assert response.status_code == 200
    assert "API Request: method=GET path=/api/users" in caplog.text
    assert "API Response: method=GET path=/api/users" in caplog.text
    assert "status_code=200" in caplog.text


@pytest.mark.asyncio
async def test_http_body_is_logged_and_replayed(caplog):
    request = _request(
        method="POST",
        body=b'{"name":"ann"}',
        headers={"content-type": "application/json"},
        query=b"q=1",
    )

    with (
        patch("middleware.request_logging.settings.LOG_HTTP_BODY", True),
        patch("middleware.request_logging.settings.LOG_HTTP_BODY_MAX_BYTES", 1024),
        caplog.at_level(logging.INFO, logger="api_logger"),
    ):
        response = await _middleware().dispatch(request, _json)
        replayed = b"".join([chunk async for chunk in response.body_iterator])

    assert replayed == b'{"ok":true}'
    assert "payload=" in caplog.text
    assert "query=" in caplog.text
    assert "data=" in caplog.text


@pytest.mark.asyncio
async def test_binary_response_body_is_omitted(caplog):
    async def image(request):
        return Response(b"\x89PNG", media_type="image/png")

    request = _request(method="PUT", body=b"abc", headers={"content-type": "text/plain"})
    with (
        patch("middleware.request_logging.settings.LOG_HTTP_BODY", True),
        patch("middleware.request_logging.settings.LOG_HTTP_BODY_MAX_BYTES", 1024),
        caplog.at_level(logging.INFO, logger="api_logger"),
    ):
        response = await _middleware().dispatch(request, image)

    assert response.status_code == 200
    assert "data=" in caplog.text
    assert "[omitted]" in caplog.text
