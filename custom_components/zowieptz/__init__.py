"""ZowiePTZ Home Assistant integration."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_VISCA_ADDRESS, DEFAULT_SCAN_INTERVAL, DOMAIN
from .visca import ViscaClient

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up ZowiePTZ from a config entry."""
    client = ViscaClient(
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        address=entry.data[CONF_VISCA_ADDRESS],
    )

    _consecutive_failures = 0
    # Tracks a just-commanded power state so a poll that catches the camera
    # mid-transition (e.g. still booting after power-on) doesn't flicker the
    # entity back to the stale reading before the camera catches up.
    pending = {"power": None, "grace": 0}

    async def _async_update_data() -> dict:
        nonlocal _consecutive_failures
        power = await client.get_power()
        if power is None:
            _consecutive_failures += 1
            last_known = coordinator.data or {}
            if last_known.get("power") is False:
                # Camera is in standby and expected to be unreachable on the
                # network until it's woken back up — keep reporting "off"
                # instead of flipping to unavailable.
                return last_known
            if _consecutive_failures >= 3:
                raise UpdateFailed("Could not retrieve power status from camera")
            # Return last known data to avoid marking unavailable on a transient blip
            return last_known
        _consecutive_failures = 0

        if pending["grace"] > 0:
            pending["grace"] -= 1
            if power != pending["power"]:
                return {"power": pending["power"]}

        return {"power": power}

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=f"{entry.data[CONF_NAME]} ZowiePTZ",
        update_method=_async_update_data,
        update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
    )

    # Initial fetch — raise ConfigEntryNotReady if camera is unreachable
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as exc:
        await client.async_close()
        raise ConfigEntryNotReady(f"Cannot connect to ZowiePTZ at {entry.data[CONF_HOST]}") from exc

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "coordinator": coordinator,
        "client": client,
        "pending": pending,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        data = hass.data[DOMAIN].pop(entry.entry_id)
        await data["client"].async_close()
    return unload_ok
