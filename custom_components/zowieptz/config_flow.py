"""Config flow for ZowiePTZ integration."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import CONF_VISCA_ADDRESS, DEFAULT_PORT, DEFAULT_VISCA_ADDRESS, DOMAIN
from .visca import ViscaClient

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME, default="ZowiePTZ"): TextSelector(),
        vol.Required(CONF_HOST): TextSelector(),
        vol.Required(CONF_PORT, default=DEFAULT_PORT): NumberSelector(
            NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required(CONF_VISCA_ADDRESS, default=DEFAULT_VISCA_ADDRESS): NumberSelector(
            NumberSelectorConfig(min=1, max=7, step=1, mode=NumberSelectorMode.BOX)
        ),
    }
)


class ZowiePTZConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ZowiePTZ."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            # NumberSelector returns floats — coerce to int
            user_input[CONF_PORT] = int(user_input[CONF_PORT])
            user_input[CONF_VISCA_ADDRESS] = int(user_input[CONF_VISCA_ADDRESS])

            await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
            self._abort_if_unique_id_configured()

            client = ViscaClient(
                host=user_input[CONF_HOST],
                port=user_input[CONF_PORT],
                address=user_input[CONF_VISCA_ADDRESS],
            )
            try:
                result = await client.get_power()
                if result is None:
                    errors["base"] = "cannot_connect"
            except (asyncio.TimeoutError, OSError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error connecting to ZowiePTZ")
                errors["base"] = "unknown"
            finally:
                await client.async_close()

            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of an existing entry."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        assert entry is not None

        errors: dict[str, str] = {}

        if user_input is not None:
            # NumberSelector returns floats — coerce to int
            user_input[CONF_PORT] = int(user_input[CONF_PORT])
            user_input[CONF_VISCA_ADDRESS] = int(user_input[CONF_VISCA_ADDRESS])

            client = ViscaClient(
                host=user_input[CONF_HOST],
                port=user_input[CONF_PORT],
                address=user_input[CONF_VISCA_ADDRESS],
            )
            try:
                result = await client.get_power()
                if result is None:
                    errors["base"] = "cannot_connect"
            except (asyncio.TimeoutError, OSError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error connecting to ZowiePTZ")
                errors["base"] = "unknown"
            finally:
                await client.async_close()

            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    title=user_input[CONF_NAME],
                    data=user_input,
                )

        # Pre-fill form with current values
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=entry.data.get(CONF_NAME, "ZowiePTZ")): TextSelector(),
                vol.Required(CONF_HOST, default=entry.data.get(CONF_HOST, "")): TextSelector(),
                vol.Required(CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_PORT)): NumberSelector(
                    NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_VISCA_ADDRESS, default=entry.data.get(CONF_VISCA_ADDRESS, DEFAULT_VISCA_ADDRESS)): NumberSelector(
                    NumberSelectorConfig(min=1, max=7, step=1, mode=NumberSelectorMode.BOX)
                ),
            }
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )
