"""Einrichtung: Name, Ort und auf Wunsch ein eigener Außenfühler."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig, LocationSelector, LocationSelectorConfig

from .const import CONF_SENSOR, CONF_SENSOR_NAME, DEFAULT_NAME, DOMAIN

SENSOR_FIELDS = {
    vol.Optional(CONF_SENSOR): EntitySelector(EntitySelectorConfig(domain="sensor")),
    vol.Optional(CONF_SENSOR_NAME): str,
}


def _place(user_input: dict[str, Any]) -> tuple[str, dict[str, float]]:
    place = user_input[CONF_LOCATION]
    lat, lon = round(place[CONF_LATITUDE], 4), round(place[CONF_LONGITUDE], 4)
    return f"{lat}_{lon}", {CONF_LATITUDE: lat, CONF_LONGITUDE: lon}


def _schema(name: str, location: dict[str, float], extra: dict | None = None) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_NAME, default=name): str,
        vol.Required(CONF_LOCATION, default=location): LocationSelector(LocationSelectorConfig(radius=False)),
        **(extra or {}),
    })


class FmfotoConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FmfotoOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            unique_id, data = _place(user_input)
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            options = {k: user_input[k] for k in (CONF_SENSOR, CONF_SENSOR_NAME) if user_input.get(k)}
            return self.async_create_entry(title=user_input[CONF_NAME], data=data, options=options)
        home = {CONF_LATITUDE: self.hass.config.latitude, CONF_LONGITUDE: self.hass.config.longitude}
        return self.async_show_form(step_id="user", data_schema=_schema(DEFAULT_NAME, home, SENSOR_FIELDS))

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ort oder Name später ändern."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            unique_id, data = _place(user_input)
            if any(e.unique_id == unique_id for e in self._async_current_entries() if e.entry_id != entry.entry_id):
                return self.async_abort(reason="already_configured")
            # Das Neuladen übernimmt der Listener in __init__
            self.hass.config_entries.async_update_entry(entry, title=user_input[CONF_NAME], unique_id=unique_id, data=data)
            return self.async_abort(reason="reconfigure_successful")
        return self.async_show_form(step_id="reconfigure", data_schema=_schema(entry.title, dict(entry.data)))


class FmfotoOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={k: v for k, v in user_input.items() if v})
        return self.async_show_form(step_id="init", data_schema=self.add_suggested_values_to_schema(
            vol.Schema(SENSOR_FIELDS), self.config_entry.options))
