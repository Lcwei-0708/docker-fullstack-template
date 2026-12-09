from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from api.debug.controller import clear_blocked_ips_api
from api.debug.controller import test_ip_detection as detect_ip
from api.debug.schema import ClearBlockedIPsResponse, IPDebugResponse


@pytest.mark.asyncio
async def test_test_ip_detection_success():
    request = MagicMock()
    payload = IPDebugResponse(
        client_host="10.0.0.8",
        x_forwarded_for="203.0.113.9",
        x_real_ip="203.0.113.5",
        detected_real_ip="203.0.113.5",
    )

    with patch(
        "api.debug.controller.get_ip_debug_info",
        new_callable=AsyncMock,
        return_value=payload,
    ):
        result = await detect_ip(request)

    assert result.code == 200
    assert result.message == "IP detection successful"
    assert result.data.detected_real_ip == "203.0.113.5"


@pytest.mark.asyncio
async def test_test_ip_detection_server_error():
    with patch(
        "api.debug.controller.get_ip_debug_info",
        new_callable=AsyncMock,
        side_effect=RuntimeError("lookup failed"),
    ):
        with pytest.raises(HTTPException) as exc:
            await detect_ip(MagicMock())

    assert exc.value.status_code == 500
    assert exc.value.detail == "Internal Server Error"


@pytest.mark.asyncio
async def test_clear_blocked_ips_api_success():
    payload = ClearBlockedIPsResponse(cleared_ips=["1.1.1.1"], count=1)

    with patch(
        "api.debug.controller.clear_blocked_ips",
        new_callable=AsyncMock,
        return_value=payload,
    ):
        result = await clear_blocked_ips_api()

    assert result.code == 200
    assert result.message == "Blocked IPs cleared successfully"
    assert result.data.count == 1
    assert result.data.cleared_ips == ["1.1.1.1"]


@pytest.mark.asyncio
async def test_clear_blocked_ips_api_server_error():
    with patch(
        "api.debug.controller.clear_blocked_ips",
        new_callable=AsyncMock,
        side_effect=RuntimeError("redis down"),
    ):
        with pytest.raises(HTTPException) as exc:
            await clear_blocked_ips_api()

    assert exc.value.status_code == 500
    assert exc.value.detail == "Internal Server Error"
