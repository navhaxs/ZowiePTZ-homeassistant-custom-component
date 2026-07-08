"""ZowiePTZ switch platform — camera power (standby) control."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import CONF_VISCA_ADDRESS, DOMAIN
from .visca import ViscaClient

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ZowiePTZ switch from a config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [ZowiePTZPowerSwitch(data["coordinator"], data["client"], entry, data["pending"])]
    )


class ZowiePTZPowerSwitch(CoordinatorEntity, SwitchEntity):
    """Switch entity representing the ZowiePTZ camera power (standby) state."""

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_has_entity_name = True
    _attr_name = "Power"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        client: ViscaClient,
        entry: ConfigEntry,
        pending: dict,
    ) -> None:
        super().__init__(coordinator)
        self._client = client
        self._entry = entry
        self._pending = pending
        self._attr_unique_id = f"{entry.entry_id}_power"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data[CONF_NAME],
            manufacturer="ZowieTek",
            model="ZowiePTZ",
            configuration_url=f"http://{entry.data[CONF_HOST]}",
        )

    @property
    def is_on(self) -> bool | None:
        """Return True when the camera is powered on (not in standby)."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("power")

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Power on the camera."""
        success = await self._client.set_power(True)
        if success:
            # Trust the command's own ack rather than immediately polling —
            # the camera may still be waking up and briefly unresponsive.
            self._pending["power"] = True
            self._pending["grace"] = 2
            self.coordinator.async_set_updated_data({"power": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Put the camera into standby."""
        success = await self._client.set_power(False)
        if success:
            # Trust the command's own ack rather than immediately polling —
            # the camera drops off the network as it enters standby, and an
            # immediate refresh would spuriously read as a failure.
            self._pending["power"] = False
            self._pending["grace"] = 2
            self.coordinator.async_set_updated_data({"power": False})
