"""Shared fixtures for the JUDO i-dos tests. No test talks to the real server."""
from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.myjudo.const import CONF_SERIAL, DOMAIN

SERIAL = "12345"
USER_INPUT = {
    "username": "test-user",
    "password": "test-password",
    CONF_SERIAL: SERIAL,
    "scan_interval": 30,
}


def default_responses() -> dict[str, dict[str, Any]]:
    """Server answers by command. Tests change single entries to cause errors."""
    data = {
        "show": [{"wtuType": "i-dos", "serial number": SERIAL}],
        "connect": "",
        "water total": "132171 0",
        "water current": "0",
        "water average": "250",
        "actual quantity": "10",
        "natural hardness": "14",
        "water daily": "10 20 -1",
        "water weekly": "100 200 -1",
        "water monthly": "1000 2000 -1",
        "water yearly": "10000 20000 -1",
        "dilution quantity": "1500",
        "concentration adjustment": "normal",
        "error state": "0",
        "dilution range": "190",
        "dilution expiry state": "0",
        "dilution quantity state": "0",
        "electrical control connection state": "0",
        "devcomm version": "1.0.11",
        "init date": "1600000000",
        "service date": "1700000000",
        "rfid dilution type": "jul-c",
        "rfid tank type": "3000",
    }
    responses = {
        command: {"status": "ok", "data": value} for command, value in data.items()
    }
    responses["login"] = {"status": "ok", "token": "test-token"}
    return responses


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def responses() -> dict[str, dict[str, Any]]:
    """Return the editable server answers."""
    return default_responses()


@pytest.fixture
def mock_judo(responses: dict[str, dict[str, Any]]) -> Generator[AsyncMock]:
    """Replace both API entry points (config flow and coordinator)."""

    async def _answer(params: dict[str, Any]) -> dict[str, Any]:
        return responses[params["command"]]

    request = AsyncMock(side_effect=_answer)
    session = MagicMock(
        get=request, aclose=AsyncMock(),
        ok_count=0, req_count=0, handshakes=1, reconnects=0,
    )
    with (
        patch("custom_components.myjudo.config_flow.judo_get", request),
        patch(
            "custom_components.myjudo.coordinator.JudoSession", return_value=session
        ),
        # The coordinator only uses asyncio for the pauses between requests.
        patch(
            "custom_components.myjudo.coordinator.asyncio",
            MagicMock(sleep=AsyncMock()),
        ),
    ):
        yield request


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a configured entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"JUDO i-dos ({SERIAL})",
        unique_id=f"myjudo_{SERIAL}",
        data=USER_INPUT,
    )
