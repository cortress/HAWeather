"""Rechenkern: dieselben Prüfwerte wie in den Tests der App."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from custom_components.fmfoto_weather.engine import astro, grassland, models, moon, report, scoring, util

VIENNA = ZoneInfo("Europe/Vienna")


def ts(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


@pytest.fixture
def fc(load):
    return models.parse_forecast(load("forecast"), load("meta")["now"])


def test_moon_phases():
    events = moon.upcoming(ts("2025-01-01"), 4, VIENNA)
    expected = [(1, "2025-01-06T23:56"), (2, "2025-01-13T22:27"), (3, "2025-01-21T20:31"), (0, "2025-01-29T12:36")]
    for event, (phase, time) in zip(events, expected):
        assert event.phase == phase and event.date == pytest.approx(ts(time), abs=180)


def test_eclipses_and_special_moons():
    e = moon.next_eclipse(ts("2025-04-01")).eclipse
    assert e.kind == moon.TOTAL and e.maximum == pytest.approx(ts("2025-09-07T18:11:48"), abs=300)
    assert (e.total[1] - e.total[0]) / 60 == pytest.approx(82, abs=4)
    assert moon.next_eclipse(ts("2026-03-10")).eclipse.kind == moon.PARTIAL
    assert moon.next_supermoon(ts("2025-10-20")).date == pytest.approx(ts("2025-11-05T13:19"), abs=180)
    fulls = [x for x in moon.upcoming(ts("2026-04-25"), 8, VIENNA) if x.phase == moon.FULL]
    assert [f.blue for f in fulls] == [False, True]
    assert moon.age(ts("2025-02-05T12:36")) == pytest.approx(7, abs=0.05)


def test_sun_matches_open_meteo(fc, load):
    meta = load("meta")
    for day in fc.daily[:5]:
        light = astro.light_times(day.date, meta["lat"], meta["lon"], fc.tz)
        assert light.sunrise == pytest.approx(day.sunrise, abs=120)
        assert light.sunset == pytest.approx(day.sunset, abs=120)
    assert astro.light_times(ts("2026-06-21T12:00"), 52.52, 13.4, ZoneInfo("Europe/Berlin")).dusk is None


def test_air_and_snow():
    assert [scoring.clarity(*x) for x in ((2, .03), (2, .15), (5, .3), (40, .5), (250, 1.2), (None, None))] == [1, 0, 2, 3, 4, 0]
    assert models.precipitation_kind(0.5, 0.28) == "snow"
    assert models.precipitation_kind(0.5, 0.15) == "mixed"
    assert models.snow_water(0.5, 2) == 0.5


def test_slurry_periods():
    d = lambda m, day: datetime(2027, m, day, 12, tzinfo=VIENNA).timestamp()
    assert [grassland.closed_period(d(*x), 47, VIENNA) for x in ((11, 29), (11, 30), (1, 10), (2, 15), (2, 16))] == [False, True, True, True, False]
    assert grassland.limited_period(d(10, 1), 47, VIENNA) and not grassland.limited_period(d(9, 30), 47, VIENNA)


def test_rain_outlook():
    slots = [NS(time=900 * i, precipitation=0.3 if 2 <= i < 5 else 0, snowfall=0.0) for i in range(12)]
    o = scoring.rain_outlook(slots, 0, 10, VIENNA)
    assert o.state == "starts" and o.start == 1800 and not o.snow
    assert scoring.rain_outlook([], 0, 10, VIENNA) is None


def test_aurora_threshold():
    assert scoring.required_kp(47.27, 11.39) == pytest.approx(8, abs=0.5)
    assert scoring.required_kp(53.55, 9.99) == pytest.approx(6, abs=0.5)


def test_format():
    assert util.f1(-0.04) == "0,0" and util.f0(1234) == "1.234" and util.num(12.0) == "12" and util.f1(-1.25) == "-1,3"


def test_report_without_side_sources(fc):
    r = report.build(fc, fc.latitude, fc.longitude, fc.hourly[0].time)
    assert r["aurora"] is None and r["air"] is None and r["foehn"] is None and len(r["grassland"]) == 3


def test_malformed():
    with pytest.raises(models.MalformedData):
        models.parse_forecast({"current": {}}, 0)
