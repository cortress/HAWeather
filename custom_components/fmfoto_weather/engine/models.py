"""Abfrage-Parameter und Umwandlung der Antworten (Open-Meteo, NOAA SWPC, CAMS)."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from .util import same_day

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"

PRESSURE_LEVELS = [1000, 975, 950, 925, 900, 850, 800, 700]

CURRENT = [
    "temperature_2m", "apparent_temperature", "relative_humidity_2m", "dew_point_2m", "weather_code", "cloud_cover",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m", "precipitation", "is_day",
]
HOURLY = [
    "temperature_2m", "relative_humidity_2m", "dew_point_2m", "apparent_temperature", "precipitation_probability",
    "precipitation", "snowfall", "weather_code", "cloud_cover", "cloud_cover_low", "cloud_cover_mid",
    "cloud_cover_high", "visibility", "wind_speed_10m", "wind_speed_80m", "wind_speed_120m", "wind_direction_10m",
    "wind_gusts_10m", "pressure_msl", "is_day", "snowfall_height", "freezing_level_height", "snow_depth",
    "soil_temperature_6cm",
] + [f"{n}_{p}hPa" for p in PRESSURE_LEVELS for n in ("temperature", "geopotential_height", "relative_humidity")]
DAILY = [
    "weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum", "precipitation_probability_max",
    "wind_speed_10m_max", "wind_gusts_10m_max", "sunrise", "sunset", "snowfall_sum", "et0_fao_evapotranspiration",
    "sunshine_duration",
]


class MalformedData(Exception):
    """Antwort passt nicht zum erwarteten Aufbau."""


def forecast_params(latitude: float, longitude: float) -> dict[str, str]:
    return {
        "latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "current": ",".join(CURRENT),
        "hourly": ",".join(HOURLY), "daily": ",".join(DAILY), "timezone": "auto", "timeformat": "unixtime",
        "wind_speed_unit": "ms", "forecast_days": "10", "forecast_hours": "72",
        "minutely_15": "precipitation,snowfall", "forecast_minutely_15": "12",
    }


def air_params(latitude: float, longitude: float) -> dict[str, str]:
    return {
        "latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "hourly": "dust,aerosol_optical_depth",
        "forecast_days": "4", "timezone": "auto", "timeformat": "unixtime",
    }


def foehn_params(region) -> dict[str, str]:
    """Nur die festen Bezugsorte, nicht der eigene Ort."""
    s, n = region.south, region.north
    return {
        "latitude": f"{s.latitude},{n.latitude}", "longitude": f"{s.longitude},{n.longitude}",
        "hourly": "pressure_msl", "forecast_hours": "72", "past_hours": "1", "timeformat": "unixtime",
    }


TITLES = {
    0: "Klar", 1: "Überwiegend klar", 2: "Teilweise bewölkt", 3: "Bedeckt", 45: "Nebel", 48: "Nebel mit Reif",
    51: "Nieselregen", 53: "Nieselregen", 55: "Nieselregen", 56: "Gefrierender Niesel", 57: "Gefrierender Niesel",
    61: "Leichter Regen", 63: "Regen", 65: "Starker Regen", 66: "Gefrierender Regen", 67: "Gefrierender Regen",
    71: "Leichter Schneefall", 73: "Schneefall", 75: "Starker Schneefall", 77: "Schneegriesel", 80: "Regenschauer",
    81: "Regenschauer", 82: "Heftige Regenschauer", 85: "Schneeschauer", 86: "Schneeschauer", 95: "Gewitter",
    96: "Gewitter mit Hagel", 99: "Gewitter mit Hagel",
}


def title(code: int) -> str:
    return TITLES.get(code, "Unbekannt")


def condition(code: int, is_day: bool = True) -> str | None:
    """Wetterlage in der Sprache von Home Assistant."""
    if code == 0:
        return "sunny" if is_day else "clear-night"
    if code in (1, 2):
        return "partlycloudy"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (56, 57, 66, 67):
        return "snowy-rainy"
    if code in (65, 82):
        return "pouring"
    if 51 <= code <= 63 or code in (80, 81):
        return "rainy"
    if 71 <= code <= 77 or code in (85, 86):
        return "snowy"
    if code in (96, 99):
        return "hail"
    return "lightning-rainy" if code == 95 else None


def wind_chill(t: float, ms: float) -> float | None:
    """Windchill (Environment Canada), nur bis 10 °C und ab 4,8 km/h."""
    v = ms * 3.6
    if t > 10 or v < 4.8:
        return None
    p = v ** 0.16
    return 13.12 + 0.6215 * t - 11.37 * p + 0.3965 * t * p


WATER_PER_CM = 10 / 7


def snow_water(precipitation: float, snowfall: float) -> float:
    return min(max(precipitation, 0), max(snowfall, 0) * WATER_PER_CM)


def precipitation_kind(precipitation: float, snowfall: float) -> str:
    if precipitation < 0.1 and snowfall < 0.1:
        return "none"
    if precipitation <= 0:
        return "snow"
    share = snow_water(precipitation, snowfall) / precipitation
    return "snow" if share >= 0.8 else "rain" if share <= 0.2 else "mixed"


class Hour(SimpleNamespace):
    @property
    def spread(self) -> float:
        return self.temperature - self.dew_point

    @property
    def wind_chill(self) -> float | None:
        return wind_chill(self.temperature, self.wind)

    @property
    def kind(self) -> str:
        return precipitation_kind(self.precipitation, self.snowfall)

    @property
    def snow_water(self) -> float:
        return snow_water(self.precipitation, self.snowfall)

    @property
    def snow_line(self) -> float | None:
        if self.snowfall_height is not None:
            return self.snowfall_height
        return None if self.freezing_level is None else self.freezing_level - 300


class Forecast(SimpleNamespace):
    def hour_at(self, t: float | None):
        if t is None:
            return None
        return next((h for h in reversed(self.hourly) if h.time <= t < h.time + 3600), None)

    def hours_on(self, t: float) -> list:
        return [h for h in self.hourly if same_day(h.time, t, self.tz)]

    def day_of(self, t: float):
        return next((d for d in self.daily if same_day(d.date, t, self.tz)), None)

    def upcoming(self, now: float) -> list:
        return [h for h in self.hourly if h.time + 3600 > now]

    def nights(self, start: float, end: float) -> list:
        events = [(d.sunrise, d.sunset) for d in self.daily if d.sunrise and d.sunset]
        if not events:
            return []
        nights = [(events[0][0] - 86400, events[0][0])]
        for i, (_, sunset) in enumerate(events):
            rise = events[i + 1][0] if i + 1 < len(events) else sunset + 14 * 3600
            nights.append((sunset, max(sunset, rise)))
        clipped = [(max(a, start), min(b, end)) for a, b in nights]
        return [[a, b] for a, b in clipped if a < b]


class _Columns:
    def __init__(self, values: dict) -> None:
        if not isinstance(values, dict) or "time" not in values:
            raise MalformedData("time")
        self.values = values
        self.count = len(values["time"])
        if any(len(v) != self.count for v in values.values()):
            raise MalformedData("columns")

    def get(self, name: str, i: int, default=None):
        value = self.values[name][i] if name in self.values else None
        return default if value is None else value


def parse_forecast(raw: dict, fetched_at: float) -> Forecast:
    try:
        return _parse_forecast(raw, fetched_at)
    except (KeyError, TypeError, ValueError) as err:
        raise MalformedData(str(err)) from err


def _parse_forecast(raw: dict, fetched_at: float) -> Forecast:
    c = raw["current"]
    for name in ("time", "temperature_2m", "wind_speed_10m", "dew_point_2m"):
        if c.get(name) is None:
            raise MalformedData(f"current.{name}")

    def cur(name, default):
        return default if c.get(name) is None else c[name]

    current = SimpleNamespace(
        time=c["time"], temperature=c["temperature_2m"],
        apparent=cur("apparent_temperature", c["temperature_2m"]), humidity=cur("relative_humidity_2m", 0),
        dew_point=c["dew_point_2m"], code=int(cur("weather_code", -1)), clouds=cur("cloud_cover", 0),
        wind=c["wind_speed_10m"], wind_direction=cur("wind_direction_10m", 0),
        gusts=cur("wind_gusts_10m", c["wind_speed_10m"]), precipitation=cur("precipitation", 0),
        is_day=c.get("is_day") == 1, wind_chill=wind_chill(c["temperature_2m"], c["wind_speed_10m"]),
    )

    h = _Columns(raw["hourly"])
    hourly = []
    for i in range(h.count):
        time, t, td = h.get("time", i), h.get("temperature_2m", i), h.get("dew_point_2m", i)
        wind, clouds = h.get("wind_speed_10m", i), h.get("cloud_cover", i)
        if None in (time, t, td, wind, clouds):
            continue
        levels = [
            SimpleNamespace(pressure=p, height=h.get(f"geopotential_height_{p}hPa", i),
                            temperature=h.get(f"temperature_{p}hPa", i),
                            humidity=h.get(f"relative_humidity_{p}hPa", i))
            for p in PRESSURE_LEVELS
            if h.get(f"temperature_{p}hPa", i) is not None and h.get(f"geopotential_height_{p}hPa", i) is not None
        ]
        hourly.append(Hour(
            time=time, temperature=t, humidity=h.get("relative_humidity_2m", i, 0), dew_point=td,
            apparent=h.get("apparent_temperature", i, t), probability=h.get("precipitation_probability", i),
            precipitation=h.get("precipitation", i, 0), snowfall=h.get("snowfall", i, 0),
            code=int(h.get("weather_code", i, -1)), clouds=clouds, clouds_low=h.get("cloud_cover_low", i, 0),
            clouds_mid=h.get("cloud_cover_mid", i, 0), clouds_high=h.get("cloud_cover_high", i, 0),
            visibility=h.get("visibility", i), wind=wind, wind80=h.get("wind_speed_80m", i),
            wind120=h.get("wind_speed_120m", i), wind_direction=h.get("wind_direction_10m", i, 0),
            gusts=h.get("wind_gusts_10m", i, wind), levels=levels, pressure=h.get("pressure_msl", i),
            is_day=h.get("is_day", i) == 1, snowfall_height=h.get("snowfall_height", i),
            freezing_level=h.get("freezing_level_height", i), snow_depth=h.get("snow_depth", i),
            soil=h.get("soil_temperature_6cm", i),
        ))

    d = _Columns(raw["daily"])
    daily = []
    for i in range(d.count):
        date, high, low = d.get("time", i), d.get("temperature_2m_max", i), d.get("temperature_2m_min", i)
        if None in (date, high, low):
            continue
        daily.append(SimpleNamespace(
            date=date, code=int(d.get("weather_code", i, -1)), high=high, low=low,
            rain=d.get("precipitation_sum", i, 0), probability=d.get("precipitation_probability_max", i),
            wind=d.get("wind_speed_10m_max", i, 0), gusts=d.get("wind_gusts_10m_max", i, 0),
            sunrise=d.get("sunrise", i), sunset=d.get("sunset", i), snow=d.get("snowfall_sum", i),
            et0=d.get("et0_fao_evapotranspiration", i), sunshine=d.get("sunshine_duration", i),
        ))

    minutely = []
    try:
        m = _Columns(raw.get("minutely_15"))
        minutely = [
            SimpleNamespace(time=m.get("time", i), precipitation=m.get("precipitation", i), snowfall=m.get("snowfall", i))
            for i in range(m.count) if m.get("time", i) is not None and m.get("precipitation", i) is not None
        ]
    except MalformedData:
        pass  # ohne 15-Minuten-Werte gibt es nur keinen Kurzzeit-Ausblick

    if not hourly or not daily:
        raise MalformedData("empty")
    return Forecast(latitude=raw["latitude"], longitude=raw["longitude"], elevation=raw["elevation"],
                    tz=ZoneInfo(raw["timezone"]), fetched_at=fetched_at, current=current, hourly=hourly,
                    daily=daily, minutely=minutely)


def parse_kp(raw: list) -> list:
    """Kp-Index in 3-Stunden-Blöcken."""
    slots = []
    for e in raw:
        try:
            start = datetime.strptime(e["time_tag"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
            slots.append(SimpleNamespace(start=start, end=start + 3 * 3600, kp=float(e["kp"])))
        except (KeyError, TypeError, ValueError):
            continue
    if not slots:
        raise MalformedData("kp")
    return sorted(slots, key=lambda s: s.start)


def parse_air(raw: dict) -> list:
    try:
        h = _Columns(raw["hourly"])
    except (KeyError, TypeError) as err:
        raise MalformedData("air") from err
    hours = [SimpleNamespace(time=h.get("time", i), dust=h.get("dust", i), depth=h.get("aerosol_optical_depth", i))
             for i in range(h.count)
             if h.get("dust", i) is not None or h.get("aerosol_optical_depth", i) is not None]
    if not hours:
        raise MalformedData("air")
    return hours


def parse_foehn(raw: list) -> list:
    """Druck Süd minus Druck Nord je Stunde."""
    try:
        south, north = (location["hourly"] for location in raw)
    except (KeyError, TypeError, ValueError) as err:
        raise MalformedData("foehn") from err
    by_time = {t: p for t, p in zip(north["time"], north["pressure_msl"]) if p is not None}
    hours = [SimpleNamespace(time=t, difference=p - by_time[t])
             for t, p in zip(south["time"], south["pressure_msl"]) if p is not None and t in by_time]
    if not hours:
        raise MalformedData("foehn")
    return hours
