"""Einrichtung: Name und Ort."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.helpers.selector import LocationSelector, LocationSelectorConfig

from .const import DEFAULT_NAME, DOMAIN


class FmfotoConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            place = user_input[CONF_LOCATION]
            lat, lon = round(place[CONF_LATITUDE], 4), round(place[CONF_LONGITUDE], 4)
            await self.async_set_unique_id(f"{lat}_{lon}")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data={CONF_LATITUDE: lat, CONF_LONGITUDE: lon})

        home = {CONF_LATITUDE: self.hass.config.latitude, CONF_LONGITUDE: self.hass.config.longitude}
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
            vol.Required(CONF_LOCATION, default=home): LocationSelector(LocationSelectorConfig(radius=False)),
        }))
