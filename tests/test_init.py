"""Test loading, unloading and diagnostics of the JUDO i-dos integration."""
from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.myjudo.const import DOMAIN
from custom_components.myjudo.diagnostics import async_get_config_entry_diagnostics

from .conftest import SERIAL, USER_INPUT


@pytest.mark.parametrize(
    ("platform", "key", "state"),
    [
        (Platform.SENSOR, "water_total_l", "132171"),
        (Platform.SELECT, "concentration_select", "normal"),
        (Platform.BINARY_SENSOR, "mineral_warning", "off"),
    ],
)
async def test_load_and_unload(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_judo: AsyncMock,
    mock_config_entry: MockConfigEntry,
    platform: Platform,
    key: str,
    state: str,
) -> None:
    """Every platform gets its values, and the entry unloads cleanly."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED

    entity_id = entity_registry.async_get_entity_id(
        platform, DOMAIN, f"myjudo_{SERIAL}_{key}"
    )
    assert entity_id
    assert hass.states.get(entity_id).state == state

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("login", "state", "reauth_flows"),
    [
        ({}, ConfigEntryState.SETUP_RETRY, 0),
        ({"status": "error", "data": "login failed"}, ConfigEntryState.SETUP_ERROR, 1),
    ],
    ids=["server-down", "wrong-password"],
)
async def test_setup_failure(
    hass: HomeAssistant,
    mock_judo: AsyncMock,
    responses: dict[str, Any],
    mock_config_entry: MockConfigEntry,
    login: dict[str, Any],
    state: ConfigEntryState,
    reauth_flows: int,
) -> None:
    """An outage is retried; only rejected credentials ask for a new login."""
    responses["login"] = login
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is state
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH] * reauth_flows


async def test_diagnostics_hide_personal_data(
    hass: HomeAssistant, mock_judo: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """The download has data but no credentials or serial number anywhere."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    result = await async_get_config_entry_diagnostics(hass, mock_config_entry)

    assert result["coordinator"]["data"]["water_total_l"] == 132171
    text = json.dumps(result, default=str)
    for secret in (USER_INPUT["username"], USER_INPUT["password"], SERIAL):
        assert secret not in text


async def test_replaced_by_local_issue(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    mock_judo: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A repair issue points to the local integration until the entry is removed."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    issue = issue_registry.async_get_issue(DOMAIN, "replaced_by_local")
    assert issue is not None
    assert issue.learn_more_url.endswith("/homeassistant-judo-idos-local")

    assert await hass.config_entries.async_remove(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert issue_registry.async_get_issue(DOMAIN, "replaced_by_local") is None
