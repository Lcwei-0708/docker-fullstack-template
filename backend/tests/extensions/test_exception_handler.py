import json

import pytest
from fastapi import FastAPI
from starlette.requests import Request

from extensions.exception_handler import add_exception_handlers


def _request():
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/boom",
        "raw_path": b"/api/boom",
        "query_string": b"",
        "headers": [],
        "client": ("198.51.100.10", 5000),
        "server": ("test", 80),
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_unhandled_exception_returns_500():
    app = FastAPI()
    add_exception_handlers(app)

    response = await app.exception_handlers[Exception](_request(), RuntimeError("boom"))

    body = json.loads(response.body)
    assert response.status_code == 500
    assert body["code"] == 500
    assert body["message"] == "Internal Server Error"
