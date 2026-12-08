"""Ja/Nein-Werte, praktisch für Automationen."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FmfotoConfigEntry
from .entity import FmfotoEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FmfotoBinary(BinarySensorEntityDescription):
    value: Callable[[dict[str, Any]], bool | None]


def _next_low(d):
    """Tiefstwert der nächsten 24 Stunden."""
    hours = [h["temp"] for h in d["hours"] if d["now"] - 3600 < h["t"] < d["now"] + 24 * 3600]
    return min(hours) if hours else None


def _below(limit):
    def check(d):
        low = _next_low(d)
        return None if low is None else low <= limit
    return check


BINARY = [
    FmfotoBinary(key="rain_soon", name="Niederschlag in 2 Stunden", icon="mdi:umbrella",
                 value=lambda d: d["rain"]["state"] != "dry" if d["rain"] else None),
    FmfotoBinary(key="foehn_active", name="Föhn aktiv", icon="mdi:image-filter-hdr",
                 value=lambda d: d["foehn"]["active"] if d["foehn"] else None),
    FmfotoBinary(key="frost", name="Frost in 24 Stunden", icon="mdi:snowflake-alert", value=_below(0)),
    FmfotoBinary(key="ground_frost", name="Bodenfrost in 24 Stunden", icon="mdi:snowflake-thermometer", value=_below(3)),
    FmfotoBinary(key="dust_active", name="Saharastaub-Lage", icon="mdi:weather-dust",
                 value=lambda d: d["air"]["now"]["level"] >= 3 if d["air"] and d["air"]["now"] else None),
    FmfotoBinary(key="astro_window", name="Astro-Fenster nächste Nacht", icon="mdi:creation",
                 value=lambda d: bool(d["astro"]["windows"])),
    FmfotoBinary(key="aurora_possible", name="Nordlicht möglich", icon="mdi:aurora",
                 value=lambda d: bool(d["aurora"]["windows"]) if d["aurora"] else None),
]


async def async_setup_entry(hass: HomeAssistant, entry: FmfotoConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities(FmfotoBinaryEntity(entry.runtime_data, d) for d in BINARY
                       if entry.runtime_data.region or not d.key.startswith("foehn"))


class FmfotoBinaryEntity(FmfotoEntity, BinarySensorEntity):
    entity_description: FmfotoBinary

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value(self.coordinator.data)
