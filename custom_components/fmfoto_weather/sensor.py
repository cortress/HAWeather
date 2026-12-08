"""Sensoren: alle Werte der App."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass as Dev, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER, DEGREE, PERCENTAGE, UnitOfLength, UnitOfPrecipitationDepth,
    UnitOfPressure, UnitOfSpeed, UnitOfTemperature, UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FmfotoConfigEntry
from .entity import FmfotoEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FmfotoSensor(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attributes: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None


def path(*keys) -> Callable[[dict[str, Any]], Any]:
    """Wert aus dem Bericht; fehlt etwas auf dem Weg, ist das Ergebnis None."""
    def read(data):
        for key in keys:
            try:
                data = data[key]
            except (KeyError, IndexError, TypeError):
                return None
        return data
    return read


def _sensor(key, name, icon, value, unit=None, dev=None, digits=None, measure=True, attributes=None):
    return FmfotoSensor(key=key, name=name, icon=icon, value=value, native_unit_of_measurement=unit, device_class=dev,
                        suggested_display_precision=digits, attributes=attributes,
                        state_class=SensorStateClass.MEASUREMENT if measure else None)


def temp(key, name, icon, *keys):
    return _sensor(key, name, icon, path(*keys), UnitOfTemperature.CELSIUS, Dev.TEMPERATURE, 1)


def pct(key, name, icon, *keys, attributes=None):
    return _sensor(key, name, icon, path(*keys), PERCENTAGE, None, 0, attributes=attributes)


def speed(key, name, icon, *keys):
    return _sensor(key, name, icon, path(*keys), UnitOfSpeed.METERS_PER_SECOND, Dev.WIND_SPEED, 1)


def metres(key, name, icon, *keys):
    return _sensor(key, name, icon, path(*keys), UnitOfLength.METERS, None, 0)


def text(key, name, icon, *keys, attributes=None):
    return _sensor(key, name, icon, path(*keys), measure=False, attributes=attributes)


def stamp(key, name, icon, *keys):
    read = path(*keys)

    def value(data):
        t = read(data)
        # Auf die Minute, damit sich der Zustand nicht bei jeder Berechnung um Sekunden ändert
        return None if t is None else datetime.fromtimestamp(round(t / 60) * 60, UTC)
    return _sensor(key, name, icon, value, dev=Dev.TIMESTAMP, measure=False)


def _grass(name):
    return lambda d: {"grund": d["grassland"][0][name], "tag": d["grassland"][0]["title"]} if d["grassland"] else None


SENSORS = [
    # Jetzt
    temp("temperature", "Temperatur", "mdi:thermometer", "current", "temp"),
    temp("feels_like", "Gefühlt", "mdi:thermometer-lines", "current", "feels"),
    temp("wind_chill", "Windchill", "mdi:snowflake-thermometer", "current", "chill"),
    temp("dew_point", "Taupunkt", "mdi:thermometer-water", "current", "dew"),
    _sensor("spread", "Taupunkt-Spread", "mdi:arrow-expand-vertical", path("current", "spread"), UnitOfTemperature.KELVIN, None, 1),
    _sensor("humidity", "Luftfeuchte", None, path("current", "hum"), PERCENTAGE, Dev.HUMIDITY, 0),
    text("condition", "Wetterlage", "mdi:weather-partly-cloudy", "current", "title"),
    pct("clouds", "Wolken", "mdi:cloud", "current", "cl"),
    pct("clouds_low", "Wolken tief", "mdi:cloud-arrow-down", "current", "c_low"),
    pct("clouds_mid", "Wolken mittel", "mdi:cloud-outline", "current", "c_mid"),
    pct("clouds_high", "Wolken hoch", "mdi:cloud-arrow-up", "current", "c_high"),
    speed("wind", "Wind", "mdi:weather-windy", "current", "wind"),
    speed("gusts", "Böen", "mdi:weather-windy-variant", "current", "gust"),
    speed("wind_80", "Wind in 80 m", "mdi:weather-windy", "current", "wind80"),
    speed("wind_120", "Wind in 120 m", "mdi:weather-windy", "current", "wind120"),
    FmfotoSensor(key="wind_direction", name="Windrichtung", icon="mdi:compass", value=path("current", "dir"),
                 native_unit_of_measurement=DEGREE, device_class=Dev.WIND_DIRECTION,
                 state_class=SensorStateClass.MEASUREMENT_ANGLE),
    _sensor("pressure", "Luftdruck", None, path("current", "hpa"), UnitOfPressure.HPA, Dev.ATMOSPHERIC_PRESSURE, 0),
    _sensor("visibility", "Sichtweite", "mdi:eye", path("current", "vis"), UnitOfLength.METERS, Dev.DISTANCE, 0),
    _sensor("precipitation", "Niederschlag", "mdi:weather-rainy", path("current", "mm"),
            UnitOfPrecipitationDepth.MILLIMETERS, None, 1),
    # Heute und morgen
    temp("high_today", "Höchstwert heute", "mdi:thermometer-chevron-up", "days", 0, "high"),
    temp("low_today", "Tiefstwert heute", "mdi:thermometer-chevron-down", "days", 0, "low"),
    temp("high_tomorrow", "Höchstwert morgen", "mdi:thermometer-chevron-up", "days", 1, "high"),
    temp("low_tomorrow", "Tiefstwert morgen", "mdi:thermometer-chevron-down", "days", 1, "low"),
    _sensor("rain_today", "Niederschlag heute", "mdi:water", path("days", 0, "mm"), UnitOfPrecipitationDepth.MILLIMETERS, None, 1),
    _sensor("rain_tomorrow", "Niederschlag morgen", "mdi:water", path("days", 1, "mm"), UnitOfPrecipitationDepth.MILLIMETERS, None, 1),
    pct("rain_probability_today", "Regenwahrscheinlichkeit heute", "mdi:water-percent", "days", 0, "pp"),
    pct("rain_probability_tomorrow", "Regenwahrscheinlichkeit morgen", "mdi:water-percent", "days", 1, "pp"),
    _sensor("sunshine_today", "Sonnenstunden heute", "mdi:white-balance-sunny", path("days", 0, "sun"), UnitOfTime.HOURS, None, 1),
    _sensor("et0_today", "Verdunstung heute", "mdi:weather-sunny-alert", path("days", 0, "et0"), UnitOfPrecipitationDepth.MILLIMETERS, None, 1),
    # Nächste 2 Stunden
    text("rain_outlook", "Nächste 2 Stunden", "mdi:umbrella", "rain", "headline"),
    stamp("rain_start", "Niederschlag beginnt", "mdi:clock-start", "rain", "start"),
    stamp("rain_stop", "Niederschlag endet", "mdi:clock-end", "rain", "stop"),
    # Schnee
    _sensor("snow_today", "Neuschnee heute", "mdi:snowflake", path("days", 0, "snow"), UnitOfLength.CENTIMETERS, None, 1),
    _sensor("snow_tomorrow", "Neuschnee morgen", "mdi:snowflake", path("days", 1, "snow"), UnitOfLength.CENTIMETERS, None, 1),
    _sensor("snow_depth", "Schneehöhe", "mdi:ruler", path("current", "snow_depth"), UnitOfLength.CENTIMETERS, None, 0),
    metres("snow_line", "Schneefallgrenze", "mdi:image-filter-hdr", "current", "line"),
    metres("freezing_level", "Nullgradgrenze", "mdi:thermometer-low", "current", "freezing"),
    text("snow_line_24h", "Schneefallgrenze 24 h", "mdi:image-filter-hdr", "snow_line", "range",
         attributes=lambda d: {"am_ort": d["snow_line"]["verdict"]} if d["snow_line"] else None),
    pct("fresh_snow", "Chance frisch verschneit", "mdi:snowflake", "snow", "value"),
    # Föhn
    _sensor("foehn_difference", "Föhn Druckunterschied", "mdi:gauge", path("foehn", "difference"), UnitOfPressure.HPA, None, 1),
    text("foehn", "Föhn", "mdi:image-filter-hdr", "foehn", "state",
         attributes=lambda d: {"vorschau": [e["headline"] for e in d["foehn"]["episodes"]]} if d["foehn"] else None),
    # Nebel und Wolkenmeer
    pct("fog_now", "Nebel jetzt", "mdi:weather-fog", "current", "fog"),
    pct("fog_morning", "Nebel am Morgen", "mdi:weather-fog", "mist", "fog",
        attributes=lambda d: {"einschätzung": d["mist"]["headline"], "gilt_für": d["mist"]["title"]}),
    pct("sea_of_clouds", "Wolkenmeer am Morgen", "mdi:image-filter-hdr", "mist", "sea"),
    metres("fog_top", "Nebel-Obergrenze", "mdi:arrow-collapse-up", "mist", "top"),
    text("inversion", "Schichtung", "mdi:layers", "current", "inversion"),
    metres("inversion_top", "Inversion Obergrenze", "mdi:layers-outline", "current", "inversion_top"),
    _sensor("inversion_strength", "Inversion Stärke", "mdi:layers-plus", path("current", "inversion_strength"), UnitOfTemperature.KELVIN, None, 1),
    # Foto und Licht
    pct("sky_sunrise", "Morgenrot", "mdi:weather-sunset-up", "sky_sunrise", "value",
        attributes=lambda d: {"grund": d["sky_sunrise"]["reason"]} if d["sky_sunrise"] else None),
    pct("sky_sunset", "Abendrot", "mdi:weather-sunset-down", "sky_sunset", "value",
        attributes=lambda d: {"grund": d["sky_sunset"]["reason"]} if d["sky_sunset"] else None),
    stamp("sunrise", "Sonnenaufgang", "mdi:weather-sunset-up", "light", 0, "sunrise"),
    stamp("sunset", "Sonnenuntergang", "mdi:weather-sunset-down", "light", 0, "sunset"),
    stamp("blue_morning", "Blaue Stunde früh", "mdi:weather-night", "light", 0, "morning_blue", 0),
    stamp("golden_morning", "Goldene Stunde früh", "mdi:white-balance-sunny", "light", 0, "morning_golden", 0),
    stamp("golden_morning_end", "Goldene Stunde früh Ende", "mdi:white-balance-sunny", "light", 0, "morning_golden", 1),
    stamp("golden_evening", "Goldene Stunde abends", "mdi:white-balance-sunny", "light", 0, "evening_golden", 0),
    stamp("blue_evening", "Blaue Stunde abends", "mdi:weather-night", "light", 0, "evening_blue", 0),
    stamp("blue_evening_end", "Blaue Stunde abends Ende", "mdi:weather-night", "light", 0, "evening_blue", 1),
    stamp("astro_dawn", "Astronomische Dämmerung früh", "mdi:weather-night", "light", 0, "dawn"),
    stamp("astro_dusk", "Astronomische Nacht ab", "mdi:weather-night", "light", 0, "dusk"),
    # Luft
    text("air", "Fernsicht", "mdi:binoculars", "air", "now", "title",
         attributes=lambda d: {"hinweis": d["air"]["now"]["tip"]} if d["air"] and d["air"]["now"] else None),
    _sensor("dust", "Saharastaub", "mdi:weather-dust", path("air", "now", "dust"), CONCENTRATION_MICROGRAMS_PER_CUBIC_METER, None, 0),
    _sensor("aod", "Trübung der Luft", "mdi:weather-hazy", path("air", "now", "aod"), None, None, 2),
    # Tau
    text("lens_fog", "Objektiv-Beschlag", "mdi:camera-iris", "dew", "lens_short"),
    text("dew", "Tau am Morgen", "mdi:water-outline", "dew", "surface_text"),
    # Grünland
    text("mowing", "Mähen", "mdi:grass", "grassland", 0, "mowing_text", attributes=_grass("mowing_reason")),
    text("slurry", "Gülle", "mdi:tractor", "grassland", 0, "slurry_text", attributes=_grass("slurry_reason")),
    text("growth", "Graswachstum", "mdi:sprout", "grassland", 0, "growth_text"),
    text("mow_window", "Mähfenster", "mdi:clock-outline", "grassland", 0, "window_text"),
    text("drying", "Abtrocknung", "mdi:weather-sunny", "grassland", 0, "drying"),
    _sensor("dry_days", "Trockene Tage am Stück", "mdi:calendar-check", path("grassland", 0, "dry_days"), UnitOfTime.DAYS, None, 0),
    temp("soil", "Bodentemperatur 6 cm", "mdi:thermometer-low", "current", "soil"),
    # Mond und Astro
    text("moon_phase", "Mondphase", "mdi:moon-waning-crescent", "moon", "phase"),
    pct("moon_light", "Mond beleuchtet", "mdi:brightness-percent", "moon", "illumination"),
    _sensor("moon_age", "Mondalter", "mdi:calendar-range", path("moon", "age"), UnitOfTime.DAYS, None, 1),
    _sensor("moon_distance", "Mondabstand", "mdi:arrow-left-right", path("moon", "distance"), UnitOfLength.KILOMETERS, None, 0),
    stamp("moonrise", "Mondaufgang", "mdi:arrow-up", "moon", "rise"),
    stamp("moonset", "Monduntergang", "mdi:arrow-down", "moon", "set"),
    text("moon_event", "Nächstes Mondereignis", "mdi:calendar-star", "moon", "next", "title"),
    stamp("moon_event_time", "Nächstes Mondereignis Zeit", "mdi:calendar-clock", "moon", "next", "t"),
    stamp("astro_start", "Astro-Fenster ab", "mdi:creation", "astro", "windows", 0, "start"),
    stamp("astro_end", "Astro-Fenster bis", "mdi:creation", "astro", "windows", 0, "end"),
    # Nordlicht
    _sensor("kp", "Kp-Index", "mdi:aurora", path("kp_now"), None, None, 1),
    _sensor("kp_max", "Kp nächste Nacht", "mdi:aurora", path("aurora", "max_kp"), None, None, 1),
    _sensor("kp_required", "Kp nötig für Nordlicht", "mdi:aurora", path("aurora", "required"), None, None, 1),
]


async def async_setup_entry(hass: HomeAssistant, entry: FmfotoConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities(FmfotoSensorEntity(entry.runtime_data, d) for d in SENSORS
                       if entry.runtime_data.region or not d.key.startswith("foehn"))


class FmfotoSensorEntity(FmfotoEntity, SensorEntity):
    entity_description: FmfotoSensor

    @property
    def native_value(self):
        return self.entity_description.value(self.coordinator.data)

    @property
    def icon(self) -> str | None:
        if self.entity_description.key == "moon_phase":
            return self.coordinator.data["moon"]["icon"]
        return self.entity_description.icon

    @property
    def extra_state_attributes(self):
        read = self.entity_description.attributes
        return read(self.coordinator.data) if read else None
