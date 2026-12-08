"""Lädt die Daten und rechnet den Bericht."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_SENSOR, CONF_SENSOR_NAME, DOMAIN, MAX_AGE, SIDE_INTERVAL, UPDATE_INTERVAL, signal
from .engine import models, report, scoring

_LOGGER = logging.getLogger(__name__)

type FmfotoConfigEntry = ConfigEntry[FmfotoCoordinator]


class FmfotoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Ein Ort: Vorhersage alle 15 Minuten, Nebenquellen stündlich."""

    config_entry: FmfotoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FmfotoConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self._session = async_get_clientsession(hass)
        self.region = scoring.foehn_region(self.latitude, self.longitude)
        self._forecast = None
        self._side: dict[str, Any] = {}
        self._side_time: dict[str, float] = {}

    async def _get(self, url: str, params: dict[str, str] | None = None) -> Any:
        async with self._session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as response:
            response.raise_for_status()
            return await response.json(content_type=None)

    async def _load_side(self, name: str, parse, url: str, params: dict[str, str] | None = None) -> None:
        """Fällt eine Nebenquelle aus, bleiben die letzten Werte stehen; die Vorhersage läuft weiter."""
        if time.time() - self._side_time.get(name, 0) < SIDE_INTERVAL:
            return
        try:
            self._side[name] = parse(await self._get(url, params))
            self._side_time[name] = time.time()
        except (aiohttp.ClientError, TimeoutError, ValueError, models.MalformedData) as err:
            _LOGGER.debug("%s nicht geladen: %s", name, err)

    async def _load_forecast(self) -> None:
        try:
            raw = await self._get(models.FORECAST_URL, models.forecast_params(self.latitude, self.longitude))
            # ZoneInfo liest beim ersten Mal eine Datei
            self._forecast = await self.hass.async_add_executor_job(models.parse_forecast, raw, time.time())
        except (aiohttp.ClientError, TimeoutError, ValueError, models.MalformedData) as err:
            if self._forecast is None or time.time() - self._forecast.fetched_at > MAX_AGE:
                raise UpdateFailed(f"Vorhersage nicht geladen: {err}") from err
            _LOGGER.debug("Vorhersage nicht geladen, letzte gilt weiter: %s", err)

    async def _async_update_data(self) -> dict[str, Any]:
        jobs = [
            self._load_forecast(),
            self._load_side("air", models.parse_air, models.AIR_URL, models.air_params(self.latitude, self.longitude)),
            self._load_side("kp", models.parse_kp, models.KP_URL),
        ]
        if self.region:
            jobs.append(self._load_side("foehn", models.parse_foehn, models.FORECAST_URL, models.foehn_params(self.region)))
        await asyncio.gather(*jobs)
        data = await self.hass.async_add_executor_job(self._build)
        async_dispatcher_send(self.hass, signal(self.config_entry.entry_id), data)
        return data

    def _build(self) -> dict[str, Any]:
        data = report.build(
            self._forecast, self.latitude, self.longitude, time.time(), kp=self._side.get("kp"),
            air=self._side.get("air"), foehn=self._side.get("foehn"), region=self.region, name=self.config_entry.title)
        options = self.config_entry.options
        data["outdoor"] = {"entity": options[CONF_SENSOR], "name": options.get(CONF_SENSOR_NAME)} if options.get(CONF_SENSOR) else None
        return data
