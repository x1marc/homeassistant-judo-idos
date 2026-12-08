"""Test setup, reauth, reconfigure and options of the JUDO i-dos integration."""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.myjudo.const import CONF_SERIAL, DOMAIN

from .conftest import SERIAL, USER_INPUT, default_responses

NO_CONTROL = {"status": "error", "data": "not connected: no electrical control found"}
NEW_LOGIN = {"username": "new-user", "password": "new-password"}

# Changed server answers -> expected error in the form.
ERRORS = [
    pytest.param({"login": {}}, "cannot_connect", id="login-timeout"),
    pytest.param(
        {"login": {"status": "error", "data": "login failed"}},
        "invalid_auth",
        id="login-rejected",
    ),
    pytest.param({"login": {"status": "ok"}}, "invalid_auth", id="login-no-token"),
    pytest.param(
        {"show": {"status": "ok", "data": [{"serial number": "99999"}]}},
        "serial_not_found",
        id="other-serial",
    ),
    pytest.param({"connect": {}}, "cannot_connect", id="connect-timeout"),
    pytest.param(
        {"connect": {"status": "error", "data": "busy"}},
        "cannot_connect",
        id="connect-rejected",
    ),
    pytest.param(
        {"connect": NO_CONTROL}, "no_electrical_control", id="electronics-offline"
    ),
    pytest.param(
        {"show": {"status": "ok", "data": []}, "connect": NO_CONTROL},
        "unsupported_device",
        id="connectivity-module",
    ),
]


async def test_user_flow(hass: HomeAssistant, mock_judo: AsyncMock) -> None:
    """Setup creates an entry, with surrounding spaces removed from the input."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "username": " test-user ",
            "password": " test-password ",
            CONF_SERIAL: f" {SERIAL} ",
            "scan_interval": 30,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"JUDO i-dos ({SERIAL})"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == f"myjudo_{SERIAL}"


@pytest.mark.parametrize(("changes", "error"), ERRORS)
async def test_user_flow_errors_recover(
    hass: HomeAssistant,
    mock_judo: AsyncMock,
    responses: dict[str, Any],
    changes: dict[str, Any],
    error: str,
) -> None:
    """Every known failure shows its own error, and a retry then works."""
    responses.update(changes)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    responses.update(default_responses())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("show", "model"),
    [
        ({"status": "ok", "data": [{"wtuType": "i-dos eco", "serial number": SERIAL}]},
         "i-dos eco"),
        ({}, "i-dos"),
    ],
    ids=["model-from-account", "fallback"],
)
async def test_connect_uses_device_model(
    hass: HomeAssistant,
    mock_judo: AsyncMock,
    responses: dict[str, Any],
    show: dict[str, Any],
    model: str,
) -> None:
    """Connect only works with the model id, so it must always be sent."""
    responses["show"] = show
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    connects = [
        call.args[0]
        for call in mock_judo.call_args_list
        if call.args[0]["command"] == "connect"
    ]
    assert connects
    assert {params["parameter"] for params in connects} == {model}


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_judo: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """The same device cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("flow", ["reauth", "reconfigure"])
async def test_update_credentials(
    hass: HomeAssistant,
    mock_judo: AsyncMock,
    responses: dict[str, Any],
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
    flow: str,
) -> None:
    """Reauth and reconfigure recover from an error and reload the entry."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    old_coordinator = mock_config_entry.runtime_data

    result = await getattr(mock_config_entry, f"start_{flow}_flow")(hass)
    assert result["type"] is FlowResultType.FORM

    responses["login"] = {"status": "error", "data": "login failed"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], NEW_LOGIN
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_judo.side_effect, answer = OSError("boom"), mock_judo.side_effect
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], NEW_LOGIN
    )
    assert result["errors"] == {"base": "cannot_connect"}

    mock_judo.side_effect = answer
    responses.update(default_responses())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], NEW_LOGIN
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == f"{flow}_successful"
    assert mock_config_entry.data == {**USER_INPUT, **NEW_LOGIN}
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_config_entry.runtime_data is not old_coordinator
    # Home Assistant stops supporting this combination in 2026.12.
    assert "has an update listener" not in caplog.text


async def test_user_flow_unexpected_exception(
    hass: HomeAssistant, mock_judo: AsyncMock
) -> None:
    """An exception while connecting shows an error, and a retry then works."""
    mock_judo.side_effect, answer = OSError("boom"), mock_judo.side_effect
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["errors"] == {"base": "cannot_connect"}

    mock_judo.side_effect = answer
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_flow(
    hass: HomeAssistant, mock_judo: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """A new poll interval is checked, saved and applied by a reload."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {"scan_interval": 4}
        )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 15}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {"scan_interval": 15}
    assert mock_config_entry.runtime_data.update_interval.total_seconds() == 15 * 60
