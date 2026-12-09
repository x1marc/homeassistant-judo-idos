from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import CONF_SERIAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import MyJudoConfigEntry, MyJudoCoordinator

PLATFORMS = [Platform.SENSOR, Platform.SELECT, Platform.BINARY_SENSOR]

# This integration is replaced by the local one; a repair issue says so.
LOCAL_INTEGRATION_URL = "https://github.com/x1marc/homeassistant-judo-idos-local"
ISSUE_REPLACED = "replaced_by_local"


async def async_setup_entry(hass: HomeAssistant, entry: MyJudoConfigEntry) -> bool:
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_REPLACED,
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_REPLACED,
        translation_placeholders={"url": LOCAL_INTEGRATION_URL},
        learn_more_url=LOCAL_INTEGRATION_URL,
    )

    # Options take precedence over the original setup value in data.
    scan_interval = entry.options.get(
        "scan_interval",
        entry.data.get("scan_interval", DEFAULT_SCAN_INTERVAL),
    )

    coordinator = MyJudoCoordinator(
        hass,
        entry,
        username=entry.data["username"],
        password=entry.data["password"],
        serial=entry.data[CONF_SERIAL],
        scan_interval_minutes=scan_interval,
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: MyJudoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: MyJudoConfigEntry) -> None:
    """Remove the replacement notice with the last entry."""
    if not hass.config_entries.async_entries(DOMAIN):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_REPLACED)
