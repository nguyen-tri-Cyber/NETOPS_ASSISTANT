import asyncio
from unittest.mock import AsyncMock, patch
import pytest
from services.mcp_tools.config import Settings
from services.mcp_tools.tools import check_port_impl


@pytest.mark.parametrize("exception,expected", [
    (ConnectionRefusedError(), "closed"), (TimeoutError(), "timeout"),
    (OSError("network unreachable"), "unreachable"),
])
def test_tcp_outcomes_are_not_conflated(exception, expected):
    async def verify():
        with patch("services.mcp_tools.tools.asyncio.open_connection", AsyncMock(side_effect=exception)):
            result = await check_port_impl("127.0.0.1", 8002, None, Settings.from_env())
        assert result["status"] == expected
    asyncio.run(verify())
