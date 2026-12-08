"""Sonne, Mond, Milchstraßen-Zentrum und Lichtzeiten (Port von Astro.swift und LightTimes.swift)."""
from __future__ import annotations

from math import acos, asin, atan2, cos, degrees as deg, pi, radians as rad, sin, tan
from types import SimpleNamespace

from .util import start_of_day


def julian_day(t: float) -> float:
    return t / 86400 + 2_440_587.5


def _horizontal(hour_angle: float, declination: float, latitude: float):
    h, dec, lat = rad(hour_angle), rad(declination), rad(latitude)
    altitude = deg(asin(max(-1, min(1, sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(h)))))
    azimuth = (deg(atan2(sin(h), cos(h) * sin(lat) - tan(dec) * cos(lat))) + 180) % 360
    return altitude, azimuth


def sun(time: float, latitude: float, longitude: float):
    """(Höhe, Azimut) in Grad, nach NOAA."""
    t = (julian_day(time) - 2_451_545) / 36525
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    c = (sin(rad(m)) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + sin(rad(2 * m)) * (0.019993 - 0.000101 * t) + sin(rad(3 * m)) * 0.000289)
    omega = 125.04 - 1934.136 * t
    lam = l0 + c - 0.00569 - 0.00478 * sin(rad(omega))
    eps0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * cos(rad(omega))
    declination = deg(asin(sin(rad(eps)) * sin(rad(lam))))
    y = tan(rad(eps / 2)) ** 2
    eot = 4 * deg(y * sin(2 * rad(l0)) - 2 * e * sin(rad(m)) + 4 * e * y * sin(rad(m)) * cos(2 * rad(l0))
                  - 0.5 * y * y * sin(4 * rad(l0)) - 1.25 * e * e * sin(2 * rad(m)))
    hour_angle = ((time % 86400) / 60 + eot + 4 * longitude) / 4 - 180
    return _horizontal(hour_angle, declination, latitude)


def _equatorial(lam: float, beta: float):
    e, l, b = rad(23.4397), rad(lam), rad(beta)
    ra = deg(atan2(sin(l) * cos(e) - tan(b) * sin(e), cos(l))) % 360
    return ra, deg(asin(sin(b) * cos(e) + cos(b) * sin(e) * sin(l)))


def moon(time: float, latitude: float, longitude: float):
    """Höhe, beleuchteter Anteil 0…1 und Phase 0…1 (0 Neumond, 0,5 Vollmond)."""
    d = julian_day(time) - 2_451_545
    m = 134.963 + 13.064993 * d
    ra, dec = _equatorial(218.316 + 13.176396 * d + 6.289 * sin(rad(m)), 5.128 * sin(rad(93.272 + 13.229350 * d)))
    dist = 385_001 - 20905 * cos(rad(m))
    ms = 357.5291 + 0.98560028 * d
    cs = 1.9148 * sin(rad(ms)) + 0.02 * sin(rad(2 * ms)) + 0.0003 * sin(rad(3 * ms))
    sra, sdec = _equatorial(ms + cs + 102.9372 + 180, 0)

    altitude, azimuth = _horizontal((280.16 + 360.9856235 * d + longitude) % 360 - ra, dec, latitude)
    altitude -= 0.95 * cos(rad(altitude))
    delta = rad(sra - ra)
    phi = acos(max(-1, min(1, sin(rad(sdec)) * sin(rad(dec)) + cos(rad(sdec)) * cos(rad(dec)) * cos(delta))))
    inc = atan2(149_598_000 * sin(phi), dist - 149_598_000 * cos(phi))
    angle = atan2(cos(rad(sdec)) * sin(delta),
                  sin(rad(sdec)) * cos(rad(dec)) - cos(rad(sdec)) * sin(rad(dec)) * cos(delta))
    return SimpleNamespace(altitude=altitude, azimuth=azimuth, illumination=(1 + cos(inc)) / 2,
                           phase=0.5 + 0.5 * inc * (-1 if angle < 0 else 1) / pi)


def galactic_center(time: float, latitude: float, longitude: float) -> float:
    d = julian_day(time) - 2_451_545
    return _horizontal((280.16 + 360.9856235 * d + longitude) % 360 - 266.405, -28.936, latitude)[0]


def crossings(start: float, end: float, threshold: float, altitude) -> list:
    """[(Zeit, steigend)] – 10-Minuten-Raster, dann auf 10 s verfeinert."""
    result = []
    t0, a0 = start, altitude(start) - threshold
    while t0 < end:
        t1 = min(t0 + 600, end)
        a1 = altitude(t1) - threshold
        if (a0 < 0) != (a1 < 0):
            low, high = t0, t1
            while high - low > 10:
                mid = (low + high) / 2
                if (altitude(mid) - threshold < 0) == (a0 < 0):
                    low = mid
                else:
                    high = mid
            result.append(((low + high) / 2, a1 > a0))
        t0, a0 = t1, a1
    return result


def light_times(day: float, latitude: float, longitude: float, tz):
    """Blaue Stunde −6° bis −4°, Goldene Stunde −4° bis +6°, Auf-/Untergang −0,833°, astronomische Nacht unter −18°."""
    start = start_of_day(day, tz)
    cache: dict[float, float] = {}

    def altitude(t):
        if t not in cache:
            cache[t] = sun(t, latitude, longitude)[0]
        return cache[t]

    def event(threshold, rising):
        return next((t for t, up in crossings(start, start + 86400, threshold, altitude) if up == rising), None)

    def span(a, b):
        return [a, b] if a is not None and b is not None and a <= b else None

    return SimpleNamespace(
        sunrise=event(-0.833, True), sunset=event(-0.833, False),
        morning_blue=span(event(-6, True), event(-4, True)), morning_golden=span(event(-4, True), event(6, True)),
        evening_golden=span(event(6, False), event(-4, False)), evening_blue=span(event(-4, False), event(-6, False)),
        dawn=event(-18, True), dusk=event(-18, False))


def moon_rise_set(day: float, latitude: float, longitude: float, tz):
    start = start_of_day(day, tz)
    found = crossings(start, start + 86400, -0.833, lambda t: moon(t, latitude, longitude).altitude)
    return next((t for t, up in found if up), None), next((t for t, up in found if not up), None)


def phase_name(phase: float) -> tuple[str, str]:
    """Name und MDI-Symbol."""
    if phase < 0.03 or phase >= 0.97:
        return "Neumond", "mdi:moon-new"
    for limit, name, icon in (
        (0.22, "Zunehmende Sichel", "waxing-crescent"), (0.28, "Erstes Viertel", "first-quarter"),
        (0.47, "Zunehmender Mond", "waxing-gibbous"), (0.53, "Vollmond", "full"),
        (0.72, "Abnehmender Mond", "waning-gibbous"), (0.78, "Letztes Viertel", "last-quarter"),
    ):
        if phase < limit:
            return name, f"mdi:moon-{icon}"
    return "Abnehmende Sichel", "mdi:moon-waning-crescent"
