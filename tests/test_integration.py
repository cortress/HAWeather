"""Einrichtung in Home Assistant: Entitäten, Vorhersage, Karten-Anbindung, Ausfälle."""
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fmfoto_weather.const import DOMAIN
from custom_components.fmfoto_weather.engine import models


@pytest.fixture
def sources(load, aioclient_mock, freezer):
    meta = load("meta")
    freezer.move_to(meta["now"] and __import__("datetime").datetime.fromtimestamp(meta["now"], __import__("datetime").UTC))

    def add(kp=200):
        aioclient_mock.clear_requests()
        aioclient_mock.get(models.FORECAST_URL, params=models.forecast_params(meta["lat"], meta["lon"]), json=load("forecast"))
        from custom_components.fmfoto_weather.engine.scoring import foehn_region
        aioclient_mock.get(models.FORECAST_URL, params=models.foehn_params(foehn_region(meta["lat"], meta["lon"])), json=load("foehn"))
        aioclient_mock.get(models.AIR_URL, json=load("air"))
        aioclient_mock.get(models.KP_URL, json=load("kp") if kp == 200 else None, status=kp)
    add()
    return add


async def setup(hass, load):
    meta = load("meta")
    entry = MockConfigEntry(domain=DOMAIN, title="FMFOTO Wetter", data={CONF_LATITUDE: meta["lat"], CONF_LONGITUDE: meta["lon"]})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities(hass, load, sources):
    entry = await setup(hass, load)
    assert entry.state is ConfigEntryState.LOADED
    states = hass.states.async_all()
    print(len(states))
    for s in sorted(states, key=lambda s: s.entity_id):
        print(s.entity_id, "=", s.state, s.attributes.get("unit_of_measurement", ""))
    assert hass.states.get("weather.fmfoto_wetter").state
    assert not [s.entity_id for s in states if s.state == "unavailable"]
    for kind, count in (("daily", 10), ("hourly", 72)):
        r = await hass.services.async_call("weather", "get_forecasts", {"entity_id": "weather.fmfoto_wetter", "type": kind},
                                           blocking=True, return_response=True)
        assert len(r["weather.fmfoto_wetter"]["forecast"]) == count
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_side_source_down(hass, load, sources):
    sources(kp=500)
    entry = await setup(hass, load)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.fmfoto_wetter_kp_index").state == "unknown"


async def test_forecast_down_keeps_last(hass, load, sources, aioclient_mock):
    entry = await setup(hass, load)
    aioclient_mock.clear_requests()
    aioclient_mock.get(models.FORECAST_URL, status=502)
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success


async def test_websocket(hass, load, sources, hass_ws_client):
    entry = await setup(hass, load)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "fmfoto_weather/subscribe"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert event["current"]["temp"] is not None and len(event["hours"]) == 72
    await entry.runtime_data.async_refresh()
    assert (await client.receive_json())["type"] == "event"


async def test_card_is_served(hass, load, sources, hass_client):
    await setup(hass, load)
    client = await hass_client()
    assert (await client.get("/fmfoto_weather/fmfoto-wetter.js")).status == 200


async def test_config_flow(hass, sources):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert flow["type"] == "form"
    with patch("custom_components.fmfoto_weather.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"name": "Berg", "location": {"latitude": 47.0, "longitude": 11.0}})
    assert result["type"] == "create_entry" and result["title"] == "Berg"
