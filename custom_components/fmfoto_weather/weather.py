"""Wetter-Entität mit Stunden- und Tagesvorhersage."""
from __future__ import annotations

from datetime import UTC, datetime
from math import isfinite

from homeassistant.components.weather import Forecast, SingleCoordinatorWeatherEntity, WeatherEntityFeature
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, UnitOfLength, UnitOfPrecipitationDepth, UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import ATTRIBUTION, CONF_SENSOR, SENSOR_MAX_AGE
from .coordinator import FmfotoConfigEntry, FmfotoCoordinator
from .entity import device_info


async def async_setup_entry(hass: HomeAssistant, entry: FmfotoConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([FmfotoWeather(entry.runtime_data)])


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).isoformat()


class FmfotoWeather(SingleCoordinatorWeatherEntity[FmfotoCoordinator]):
    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = ATTRIBUTION
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_native_visibility_unit = UnitOfLength.METERS
    _attr_supported_features = WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY

    def __init__(self, coordinator: FmfotoCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_weather"
        self._attr_device_info = device_info(coordinator)
        self._sensor: str | None = coordinator.config_entry.options.get(CONF_SENSOR)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._sensor:
            self.async_on_remove(async_track_state_change_event(
                self.hass, [self._sensor], self._sensor_changed))

    @callback
    def _sensor_changed(self, event: Event) -> None:
        self.async_write_ha_state()

    @property
    def _now(self) -> dict:
        return self.coordinator.data["current"]

    @property
    def condition(self) -> str | None:
        return self._now["cond"]

    @property
    def native_temperature(self) -> float:
        """Eigener Außenfühler, wenn er frisch ist; sonst der Modellwert."""
        own = self._own_temperature()
        return self._now["temp"] if own is None else own

    def _own_temperature(self) -> float | None:
        state = self.hass.states.get(self._sensor) if self._sensor else None
        if state is None or (dt_util.utcnow() - state.last_reported).total_seconds() > SENSOR_MAX_AGE:
            return None
        try:
            value = float(state.state)
            value = TemperatureConverter.convert(
                value, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfTemperature.CELSIUS), UnitOfTemperature.CELSIUS)
        except (ValueError, HomeAssistantError):
            return None
        return value if isfinite(value) else None

    @property
    def native_apparent_temperature(self) -> float:
        return self._now["feels"]

    @property
    def native_dew_point(self) -> float:
        return self._now["dew"]

    @property
    def humidity(self) -> float:
        return self._now["hum"]

    @property
    def cloud_coverage(self) -> float:
        return self._now["cl"]

    @property
    def native_pressure(self) -> float | None:
        return self._now["hpa"]

    @property
    def native_visibility(self) -> float | None:
        return self._now["vis"]

    @property
    def native_wind_speed(self) -> float:
        return self._now["wind"]

    @property
    def native_wind_gust_speed(self) -> float:
        return self._now["gust"]

    @property
    def wind_bearing(self) -> float:
        return self._now["dir"]

    @callback
    def _async_forecast_daily(self) -> list[Forecast]:
        return [Forecast(
            datetime=_iso(d["t"]), condition=d["cond"], native_temperature=d["high"], native_templow=d["low"],
            native_precipitation=d["mm"], precipitation_probability=d["pp"], native_wind_speed=d["wind"],
            native_wind_gust_speed=d["gust"],
        ) for d in self.coordinator.data["days"]]

    @callback
    def _async_forecast_hourly(self) -> list[Forecast]:
        return [Forecast(
            datetime=_iso(h["t"]), condition=h["cond"], native_temperature=h["temp"],
            native_apparent_temperature=h["feels"], native_dew_point=h["dew"], humidity=h["hum"],
            native_precipitation=h["mm"], precipitation_probability=h["pp"], cloud_coverage=h["cl"],
            native_pressure=h["hpa"], native_wind_speed=h["wind"], native_wind_gust_speed=h["gust"],
            wind_bearing=h["dir"],
        ) for h in self.coordinator.data["hours"]]
