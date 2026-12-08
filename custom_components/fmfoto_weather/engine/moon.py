"""Mondereignisse: Hauptphasen, Supermond/Minimond, Blauer Mond, Mondfinsternisse (Port von MoonEvents.swift).

Phasen und Finsternisse nach Meeus, „Astronomical Algorithms“ Kap. 49 und 54, Abstand nach Kap. 47 (Hauptterme).
"""
from __future__ import annotations

from math import cos, floor, radians as rad, sin, sqrt
from types import SimpleNamespace

from .astro import julian_day, moon
from .util import f0, local, rnd

SUPERMOON, MICROMOON = 360_000.0, 405_000.0
DELTA_T = 69.0
NEW, FIRST, FULL, LAST = range(4)
NAMES = ["Neumond", "Erstes Viertel", "Vollmond", "Letztes Viertel"]
ICONS = ["mdi:moon-new", "mdi:moon-first-quarter", "mdi:moon-full", "mdi:moon-last-quarter"]
PENUMBRAL, PARTIAL, TOTAL = range(3)
ECLIPSES = ["Halbschatten-Mondfinsternis", "Partielle Mondfinsternis", "Blutmond"]

PLANETS = [
    (0.000325, 299.77, 0.107408), (0.000165, 251.88, 0.016321), (0.000164, 251.83, 26.651886),
    (0.000126, 349.42, 36.412478), (0.000110, 84.66, 18.206239), (0.000062, 141.74, 53.303771),
    (0.000060, 207.14, 2.453732), (0.000056, 154.84, 7.306860), (0.000047, 34.52, 27.261239),
    (0.000042, 207.19, 0.121824), (0.000040, 291.34, 1.844379), (0.000037, 161.72, 24.198154),
    (0.000035, 239.56, 25.513099), (0.000023, 331.55, 3.592518),
]
# (D, M, M', F, Koeffizient in 0,001 km)
TERMS = [
    (0, 0, 1, 0, -20905355), (2, 0, -1, 0, -3699111), (2, 0, 0, 0, -2955968),
    (0, 0, 2, 0, -569925), (0, 1, 0, 0, 48888), (0, 0, 0, 2, -3149),
    (2, 0, -2, 0, 246158), (2, -1, -1, 0, -152138), (2, 0, 1, 0, -170733),
    (2, -1, 0, 0, -204586), (0, 1, -1, 0, -129620), (1, 0, 0, 0, 108743),
    (0, 1, 1, 0, 104755), (2, 0, 0, -2, 10321), (0, 0, 1, -2, 79661),
    (4, 0, -1, 0, -34782), (0, 0, 3, 0, -23210), (4, 0, -2, 0, -21636),
    (2, 1, -1, 0, 24208), (2, 1, 0, 0, 30824), (1, 0, -1, 0, -8379),
    (1, 1, 0, 0, -16675), (2, -1, 1, 0, -12831), (2, 0, 2, 0, -10445),
    (4, 0, 0, 0, -11650), (2, 0, -3, 0, 14403), (0, 1, -2, 0, -7003),
    (2, -1, -2, 0, 10056), (1, 0, 1, 0, 6322), (2, -2, 0, 0, -9884),
    (0, 1, 2, 0, 5751), (2, -2, -1, 0, -4950), (2, 0, 1, -2, 4130),
    (4, -1, -1, 0, -3958), (3, 0, -1, 0, 3258), (2, 1, 1, 0, 2616),
    (4, -1, -2, 0, -1897), (0, 2, -1, 0, -2117), (2, 2, -1, 0, 2354),
    (4, 0, 1, 0, -1423), (0, 0, 4, 0, -1117), (4, -1, 0, 0, -1571),
    (1, 0, -2, 0, -1739), (2, 0, -1, 2, -4421), (0, 2, 1, 0, 1165),
    (2, 0, -4, 0, 8752),
]


def _time(jde: float) -> float:
    return (jde - 2_440_587.5) * 86400 - DELTA_T


def _k_approx(t: float) -> float:
    return (julian_day(t) - 2_451_545) / 365.25 * 12.3685


def _arguments(k: float):
    t = k / 1236.85
    t2, t3, t4 = t * t, t ** 3, t ** 4
    return SimpleNamespace(
        t=t,
        jde=2_451_550.09766 + 29.530588861 * k + 0.00015437 * t2 - 0.000000150 * t3 + 0.00000000073 * t4,
        e=1 - 0.002516 * t - 0.0000074 * t2,
        m=rad(2.5534 + 29.10535670 * k - 0.0000014 * t2 - 0.00000011 * t3),
        mp=rad(201.5643 + 385.81693528 * k + 0.0107582 * t2 + 0.00001238 * t3 - 0.000000058 * t4),
        f=rad(160.7108 + 390.67050284 * k - 0.0016118 * t2 - 0.00000227 * t3 + 0.000000011 * t4),
        om=rad(124.7746 - 1.56375588 * k + 0.0020672 * t2 + 0.00000215 * t3))


def phase_time(k: float, phase: int) -> float:
    a = _arguments(k)
    e, m, mp, f, om = a.e, a.m, a.mp, a.f, a.om
    if phase in (NEW, FULL):
        new = phase == NEW
        c = ((-0.40720 if new else -0.40614) * sin(mp) + (0.17241 if new else 0.17302) * e * sin(m) + (0.01608 if
             new else 0.01614) * sin(2 * mp) + (0.01039 if new else 0.01043) * sin(2 * f) + (0.00739 if new else
             0.00734) * e * sin(mp - m) + (-0.00514 if new else -0.00515) * e * sin(mp + m) + (0.00208 if new else
             0.00209) * e * e * sin(2 * m))
        c += (-0.00111 * sin(mp - 2 * f) - 0.00057 * sin(mp + 2 * f) + 0.00056 * e * sin(2 * mp + m) - 0.00042 *
              sin(3 * mp) + 0.00042 * e * sin(m + 2 * f) + 0.00038 * e * sin(m - 2 * f) - 0.00024 * e * sin(2 * mp -
              m) - 0.00017 * sin(om) - 0.00007 * sin(mp + 2 * m) + 0.00004 * sin(2 * mp - 2 * f) + 0.00004 * sin(3 *
              m) + 0.00003 * sin(mp + m - 2 * f) + 0.00003 * sin(2 * mp + 2 * f) - 0.00003 * sin(mp + m + 2 * f) +
              0.00003 * sin(mp - m + 2 * f) - 0.00002 * sin(mp - m - 2 * f) - 0.00002 * sin(3 * mp + m) + 0.00002 *
              sin(4 * mp))
    else:
        c = (-0.62801 * sin(mp) + 0.17172 * e * sin(m) - 0.01183 * e * sin(mp + m) + 0.00862 * sin(2 * mp) + 0.00804
             * sin(2 * f) + 0.00454 * e * sin(mp - m) + 0.00204 * e * e * sin(2 * m) - 0.00180 * sin(mp - 2 * f) -
             0.00070 * sin(mp + 2 * f) - 0.00040 * sin(3 * mp) - 0.00034 * e * sin(2 * mp - m) + 0.00032 * e * sin(m
             + 2 * f) + 0.00032 * e * sin(m - 2 * f) - 0.00028 * e * e * sin(mp + 2 * m) + 0.00027 * e * sin(2 * mp
             + m) - 0.00017 * sin(om) - 0.00005 * sin(mp - m - 2 * f) + 0.00004 * sin(2 * mp + 2 * f) - 0.00004 *
             sin(mp + m + 2 * f) + 0.00004 * sin(mp - 2 * m) + 0.00003 * sin(mp + m - 2 * f) + 0.00003 * sin(3 * m)
             + 0.00002 * sin(2 * mp - 2 * f) + 0.00002 * sin(mp - m + 2 * f) - 0.00002 * sin(3 * mp + m))
        w = (0.00306 - 0.00038 * e * cos(m) + 0.00026 * cos(mp) - 0.00002 * cos(mp - m) + 0.00002 * cos(mp + m) +
             0.00002 * cos(2 * f))
        c += w if phase == FIRST else -w
    for i, (amount, base, rate) in enumerate(PLANETS):
        c += amount * sin(rad(base + rate * k - (0.009173 * a.t * a.t if i == 0 else 0)))
    return _time(a.jde + c)


def lunar_eclipse(k: float):
    """Mondfinsternis beim Vollmond k (ganzzahlig + 0,5), sonst None."""
    a = _arguments(k)
    if abs(sin(a.f)) > 0.36:
        return None
    e, m, mp, om = a.e, a.m, a.mp, a.om
    f1 = a.f - rad(0.02665) * sin(om)
    a1 = rad(299.77 + 0.107408 * k - 0.009173 * a.t * a.t)
    jde_max = (a.jde - 0.4065 * sin(mp) + 0.1727 * e * sin(m) + 0.0161 * sin(2 * mp) - 0.0097 * sin(2 * f1) + 0.0073
               * e * sin(mp - m) - 0.0050 * e * sin(mp + m) - 0.0023 * sin(mp - 2 * f1) + 0.0021 * e * sin(2 * m) +
               0.0012 * sin(mp + 2 * f1) + 0.0006 * e * sin(2 * mp + m) - 0.0004 * sin(3 * mp) - 0.0003 * e * sin(m
               + 2 * f1) + 0.0003 * sin(a1) - 0.0002 * e * sin(m - 2 * f1) - 0.0002 * e * sin(2 * mp - m) - 0.0002 *
               sin(om))
    p = (0.2070* e * sin(m) + 0.0024 * e * sin(2 * m) - 0.0392 * sin(mp) + 0.0116 * sin(2 * mp) - 0.0073 * e * sin(mp + m)
         + 0.0067 * e * sin(mp - m) + 0.0118 * sin(2 * f1))
    q = (5.2207- 0.0048 * e * cos(m) + 0.0020 * e * cos(2 * m) - 0.3299 * cos(mp) - 0.0060 * e * cos(mp + m) + 0.0041 * e
         * cos(mp - m))
    gamma = (p * cos(f1) + q * sin(f1)) * (1 - 0.0048 * abs(cos(f1)))
    u = 0.0059 + 0.0046 * e * cos(m) - 0.0182 * cos(mp) + 0.0004 * cos(2 * mp) - 0.0005 * cos(m + mp)
    umbral = (1.0128 - u - abs(gamma)) / 0.5450
    if (1.5573 + u - abs(gamma)) / 0.5450 <= 0:
        return None
    n = 0.5458 + 0.0400 * cos(mp)

    def span(radius):
        s = radius * radius - gamma * gamma
        if s <= 0:
            return None
        half = 60 / n * sqrt(s) / 1440
        return [_time(jde_max - half), _time(jde_max + half)]

    penumbral = span(1.5573 + u)
    if penumbral is None:
        return None
    partial = span(1.0128 - u) if umbral > 0 else None
    total = span(0.4678 - u) if umbral >= 1 else None
    return SimpleNamespace(kind=TOTAL if total else PARTIAL if partial else PENUMBRAL, maximum=_time(jde_max),
                           penumbral=penumbral, partial=partial, total=total, magnitude=umbral)


def distance(t: float) -> float:
    """Abstand Erde–Mond in km."""
    c = (julian_day(t) + DELTA_T / 86400 - 2_451_545) / 36525
    c2, c3, c4 = c * c, c ** 3, c ** 4
    d = rad(297.8501921 + 445267.1114034 * c - 0.0018819 * c2 + c3 / 545868 - c4 / 113065000)
    m = rad(357.5291092 + 35999.0502909 * c - 0.0001536 * c2 + c3 / 24490000)
    mp = rad(134.9633964 + 477198.8675055 * c + 0.0087414 * c2 + c3 / 69699 - c4 / 14712000)
    f = rad(93.2720950 + 483202.0175233 * c - 0.0036539 * c2 - c3 / 3526000 + c4 / 863310000)
    e = 1 - 0.002516 * c - 0.0000074 * c2
    total = sum(k * e ** abs(cm) * cos(cd * d + cm * m + cmp * mp + cf * f) for cd, cm, cmp, cf, k in TERMS)
    return 385_000.56 + total / 1000


def _event(k: float, phase: int, eclipse=None, blue: bool = False):
    date = phase_time(k, phase)
    dist = distance(date)
    full = phase == FULL
    ev = SimpleNamespace(phase=phase, date=date, distance=dist, eclipse=eclipse, blue=blue,
                         supermoon=full and dist < SUPERMOON, micromoon=full and dist > MICROMOON)
    ev.blood = eclipse is not None and eclipse.kind == TOTAL
    ev.special = ev.supermoon or ev.micromoon or blue or (eclipse is not None and eclipse.kind >= PARTIAL)
    if eclipse is not None:
        ev.title = ECLIPSES[eclipse.kind]
    else:
        parts = [n for on, n in ((ev.supermoon, "Supermond"), (ev.micromoon, "Minimond"), (blue, "Blauer Mond")) if on]
        ev.title = " · ".join(parts) or NAMES[phase]
    sub = [NAMES[phase]] if eclipse is not None or ev.supermoon or ev.micromoon or blue else []
    if full:
        sub.append(f0(rnd(dist / 1000) * 1000) + " km")
    ev.subtitle = " · ".join(sub)
    return ev


def upcoming(start: float, count: int, tz) -> list:
    """Hauptphasen nach start, aufsteigend."""
    k = floor(_k_approx(start) - 1)
    events, previous = [], None
    while len(events) < count:
        for phase in range(4):
            kk = k + phase / 4
            eclipse, blue = None, False
            if phase == FULL:
                eclipse = lunar_eclipse(kk)
                date = local(phase_time(kk, FULL), tz)
                blue = previous is not None and (previous.year, previous.month) == (date.year, date.month)
                previous = date
            ev = _event(kk, phase, eclipse, blue)
            if ev.date > start and len(events) < count:
                events.append(ev)
        k += 1
    return events


def next_eclipse(start: float, minimum: int = PARTIAL, months: int = 48):
    k = floor(_k_approx(start) - 1) + 0.5
    for i in range(months):
        eclipse = lunar_eclipse(k + i)
        if eclipse and eclipse.kind >= minimum and eclipse.penumbral[1] > start:
            return _event(k + i, FULL, eclipse)
    return None


def next_supermoon(start: float, months: int = 24):
    k = floor(_k_approx(start) - 1) + 0.5
    for i in range(months):
        ev = _event(k + i, FULL)
        if ev.date > start and ev.supermoon:
            return ev
    return None


def age(t: float) -> float:
    """Mondalter in Tagen."""
    k = floor(_k_approx(t)) + 1
    while phase_time(k, NEW) > t:
        k -= 1
    return (t - phase_time(k, NEW)) / 86400


def is_visible(eclipse, latitude: float, longitude: float) -> bool:
    start, end = eclipse.total or eclipse.partial or eclipse.penumbral
    step = max(60, (end - start) / 20)
    t = start
    while t <= end:
        if moon(t, latitude, longitude).altitude > 0:
            return True
        t += step
    return False
