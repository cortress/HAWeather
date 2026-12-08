"""FMFOTO Weather: Wetterdienst der App für Home Assistant."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import websocket
from .const import DOMAIN, URL_BASE
from .coordinator import FmfotoConfigEntry, FmfotoCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.WEATHER]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karten ausliefern. Sie laden in jedem Dashboard von selbst, ohne Ressourcen-Eintrag."""
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(URL_BASE, str(folder), True)])
    version = (await async_get_integration(hass, DOMAIN)).version
    frontend.add_extra_js_url(hass, f"{URL_BASE}/fmfoto-wetter.js?v={version}")
    websocket.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FmfotoConfigEntry) -> bool:
    coordinator = FmfotoCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    if coordinator.region is None:
        # Nach einem Ortswechsel aus den Alpen hinaus bleiben sonst tote Föhn-Entitäten stehen
        registry = er.async_get(hass)
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            if item.unique_id.startswith(f"{entry.entry_id}_foehn"):
                registry.async_remove(item.entity_id)
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload(hass: HomeAssistant, entry: FmfotoConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FmfotoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
