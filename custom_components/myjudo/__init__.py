from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_SERIAL, DEFAULT_SCAN_INTERVAL
from .coordinator import MyJudoConfigEntry, MyJudoCoordinator

PLATFORMS = [Platform.SENSOR, Platform.SELECT, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MyJudoConfigEntry) -> bool:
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
