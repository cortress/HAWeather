"""Bewertungen aus der App: Regen 2 h, Nebel, Inversion, Wolkenmeer, Föhn, Luft, Licht, Schnee, Tau, Astro, Nordlicht."""
from __future__ import annotations

from math import asin, cos, degrees, radians as rad, sin
from types import SimpleNamespace

from . import astro
from .models import snow_water
from .util import add_days, distance, f0, f1, hhmm, local, percent, rnd, same_day, start_of_day

# MARK: Regen der nächsten 2 Stunden

RAIN_THRESHOLD = 0.1


def rain_outlook(minutely: list, temperature: float, now: float, tz):
    slots = [s for s in minutely if s.time + 900 > now][:8]
    if len(slots) < 4 or slots[0].time > now + 900:
        return None
    wet = [s.precipitation >= RAIN_THRESHOLD for s in slots]
    end = slots[-1].time + 900

    def intensity(start):
        peak = 0
        for s in slots[start:]:
            if s.precipitation < RAIN_THRESHOLD:
                break
            peak = max(peak, s.precipitation)
        rate = peak * 4
        return "stark" if rate >= 10 else "mäßig" if rate >= 2.5 else "leicht"

    wet_slots = [s for s in slots if s.precipitation >= RAIN_THRESHOLD]
    if wet_slots and all(s.snowfall is not None for s in wet_slots):
        snow = sum(snow_water(s.precipitation, s.snowfall) for s in wet_slots) >= sum(s.precipitation for s in wet_slots) / 2
    else:
        snow = temperature <= 1
    what = "Schnee" if snow else "Regen"

    start = stop = None
    if wet[0]:
        state, start = "ongoing", slots[0].time
        stop = next((s.time for s, w in zip(slots, wet) if not w), None)
        headline = (f"{what} ({intensity(0)}) hält mind. 2 Stunden an" if stop is None
                    else f"{what} ({intensity(0)}) bis ca. {hhmm(stop, tz)}")
    elif any(wet):
        i = wet.index(True)
        state, start = "starts", slots[i].time
        headline = f"{what} ab ca. {hhmm(start, tz)}, {intensity(i)}"
    else:
        state, headline = "dry", f"Trocken bis mind. {hhmm(end, tz)}"
    return SimpleNamespace(slots=slots, state=state, snow=snow, start=start, stop=stop, end=end, headline=headline)


# MARK: Inversion, Nebel, Wolkenmeer

def inversion(hour, ground: float):
    """Bodennahe stabile Schicht (Abnahme unter 2 °C/km über mindestens 150 m), sonst None."""
    profile = [(ground, hour.temperature)] + sorted(
        (l.height, l.temperature) for l in hour.levels if ground + 30 < l.height < ground + 2500)
    top = 0
    for i in range(1, len(profile)):
        lapse = (profile[i][1] - profile[i - 1][1]) / (profile[i][0] - profile[i - 1][0]) * 1000
        if lapse <= -2:
            break
        top = i
    if top == 0 or profile[top][0] - ground < 150:
        return None
    height = profile[top][0]
    strength = max(t for _, t in profile[:top + 1]) - hour.temperature
    above = min((l for l in hour.levels if l.height > height), key=lambda l: l.height, default=None)
    label = "Kräftige Inversion" if strength >= 2 else "Inversion" if strength >= 0.5 else "Stabile Schichtung"
    return SimpleNamespace(top=height, strength=strength, humidity_above=above.humidity if above else None,
                           is_inversion=strength >= 0.5, label=label)


def fog_label(value: int) -> str:
    return ("Gering" if value < 25 else "Möglich" if value < 50
            else "Wahrscheinlich" if value < 75 else "Sehr wahrscheinlich")


def fog_score(hour, previous: list, inv):
    reasons = []

    def add(points, text):
        reasons.append((text, points))

    spread = hour.spread
    if spread <= 0.5:
        add(40, f"Taupunkt fast erreicht (Spread {f1(spread)} °C)")
    elif spread <= 1:
        add(32, f"Spread nur {f1(spread)} °C")
    elif spread <= 2:
        add(20, f"Spread {f1(spread)} °C")
    elif spread <= 3:
        add(8, f"Spread {f1(spread)} °C")

    for limit, points in ((97, 15), (93, 10), (88, 5)):
        if hour.humidity >= limit:
            add(points, f"Luftfeuchte {percent(hour.humidity)}")
            break

    if hour.wind <= 1:
        add(15, "Windstill")
    elif hour.wind <= 2:
        add(10, "Schwacher Wind")
    elif hour.wind <= 3.5:
        add(4, "Mäßiger Wind")
    elif hour.wind >= 5:
        add(-15, "Wind durchmischt die Luft")

    if hour.visibility is not None:
        if hour.visibility < 1000:
            add(25, f"Modell-Sicht {distance(hour.visibility)}")
        elif hour.visibility < 3000:
            add(12, f"Modell-Sicht {distance(hour.visibility)}")
        elif hour.visibility < 8000:
            add(4, "Dunst")

    if hour.clouds_low >= 80 and spread <= 1:
        add(5, "Tiefe Wolken bis zum Boden")
    night = previous[-6:]
    if night and sum(h.clouds for h in night) / len(night) < 40 and any(not h.is_day for h in night):
        add(8, "Klare Nacht kühlt stark aus")
    if inv is not None:
        add(7, "Inversion hält feuchte Luft im Tal")
    if hour.precipitation >= 0.2:
        add(-20, "Niederschlag")

    value = min(100, max(0, sum(p for _, p in reasons)))
    return SimpleNamespace(time=hour.time, value=value, reasons=sorted(reasons, key=lambda r: -r[1]),
                           label=fog_label(value))


def fog_scores(fc) -> list:
    return [fog_score(h, fc.hourly[max(0, i - 6):i], inversion(h, fc.elevation)) for i, h in enumerate(fc.hourly)]


def sea_of_clouds(hour, fog_value: int, ground: float):
    inv = inversion(hour, ground)
    chance = 0
    if inv:
        valley = max(fog_value, hour.clouds_low * 0.9) / 100
        humidity = 75 if inv.humidity_above is None else inv.humidity_above
        dry = 1 if humidity < 70 else 0.6 if humidity < 85 else 0.25
        chance = min(100, rnd(valley * (1 if inv.is_inversion else 0.6) * dry * (0.6 if hour.clouds_high >= 90 else 1) * 100))
    label = ("Unwahrscheinlich" if chance < 20 else "Möglich" if chance < 45
             else "Gute Chance" if chance < 70 else "Sehr gute Chance")
    return SimpleNamespace(time=hour.time, chance=chance, inversion=inv, label=label)


# MARK: Föhn

def _point(name, latitude, longitude):
    return SimpleNamespace(name=name, latitude=latitude, longitude=longitude)


FOEHN_REGIONS = [
    SimpleNamespace(id="east", south=_point("Bozen", 46.50, 11.35), north=_point("Innsbruck", 47.26, 11.39),
                    divide=47.0, latitudes=(46.0, 47.9), longitudes=(10.0, 13.8)),
    SimpleNamespace(id="west", south=_point("Lugano", 46.00, 8.96), north=_point("Zürich", 47.38, 8.54),
                    divide=46.56, latitudes=(45.7, 47.7), longitudes=(6.8, 10.0)),
]


def foehn_region(latitude: float, longitude: float):
    """Region für einen Ort, None außerhalb des Föhngebiets (Alpen und Alpenrand)."""
    return next((r for r in FOEHN_REGIONS if r.latitudes[0] <= latitude <= r.latitudes[1]
                 and r.longitudes[0] <= longitude <= r.longitudes[1]), None)


def foehn_strength(difference: float) -> int:
    """0 kein, 1 mäßig (ab 4 hPa), 2 kräftig (ab 8 hPa)."""
    value = abs(difference)
    return 2 if value >= 8 else 1 if value >= 4 else 0


FOEHN_STRENGTHS = ["kein Föhn", "mäßig", "kräftig"]


def foehn_state(difference: float, region, latitude: float):
    south = difference >= 0
    lee = latitude >= region.divide if south else latitude < region.divide
    title = "Südföhn" if south else "Nordföhn"
    return SimpleNamespace(difference=difference, south=south, strength=foehn_strength(difference), lee=lee,
                           name=title if lee else f"Staulage ({title})")


def foehn_episodes(hours: list, region, latitude: float, now: float, limit: int = 48) -> list:
    result = []
    for h in hours:
        if h.time + 3600 <= now or h.time >= now + limit * 3600:
            continue
        s = foehn_state(h.difference, region, latitude)
        if s.strength == 0:
            continue
        last = result[-1] if result else None
        if last and last.south == s.south and h.time - last.end <= 3600:
            last.end = h.time + 3600
            last.peak = max(last.peak, abs(h.difference))
        else:
            result.append(SimpleNamespace(south=s.south, lee=s.lee, name=s.name, start=h.time, end=h.time + 3600,
                                          peak=abs(h.difference)))
    return result


# MARK: Luft und Fernsicht

NORMAL, VERY_CLEAR, HAZY, DUST, HEAVY_DUST = range(5)
CLARITY = [
    ("Normale Sicht", "Normal", "mdi:eye-outline", "Keine Besonderheiten bei Fernsicht und Himmelsfarbe."),
    ("Sehr klare Luft", "Klare Luft", "mdi:binoculars",
     "Weite Fernsicht und satte Farben, Berge am Horizont scharf. Gut für Panoramen, Tele auf ferne Gipfel und Astro."),
    ("Dunstig", "Dunst", "mdi:weather-hazy",
     "Weiche Fernsicht: Bergketten staffeln sich in Blautönen – schön für Ebenen im Tele, schlecht für Weitsicht."),
    ("Saharastaub", "Staub", "mdi:weather-dust",
     "Milchiger, gelblicher Himmel, blasse Sonne. Sonnenauf- und -untergang oft kräftig orange, Fernsicht und Astro schlecht."),
    ("Viel Saharastaub", "Staub", "mdi:weather-dust",
     "Der Himmel kann gelb-orange werden, die Sonne steht als blasse Scheibe. Besondere Stimmung, aber kaum Fernsicht; "
     "Staub färbt Schnee und Autos."),
]


def clarity(dust, depth) -> int:
    dust = dust or 0
    if dust >= 100:
        return HEAVY_DUST
    if dust >= 25:
        return DUST
    if depth is not None and depth >= 0.25:
        return HAZY
    return VERY_CLEAR if depth is not None and depth <= 0.04 else NORMAL


def view_block(hour):
    """Was trotz sauberer Luft die Fernsicht nimmt: (Art, Titel, kurz, Symbol)."""
    if hour.precipitation >= 0.1:
        return _block("precipitation")
    if hour.visibility is not None and hour.visibility < 10_000:
        return _block("visibility", hour.visibility)
    if hour.clouds_low >= 70:
        return _block("low")
    return _block("overcast") if hour.clouds >= 90 else None


def _block(kind, meters=None):
    title, short, icon = {
        "precipitation": ("Niederschlag, kaum Fernsicht", "Nass", "mdi:weather-rainy"),
        "visibility": (f"Sicht nur {distance(meters or 0)}", "Trüb", "mdi:weather-fog"),
        "low": ("Tiefe Wolken verdecken die Berge", "Tiefe Wolken", "mdi:weather-cloudy"),
        "overcast": ("Bedeckt", "Bedeckt", "mdi:weather-cloudy"),
    }[kind]
    return SimpleNamespace(kind=kind, meters=meters, title=title, short=short, icon=icon)


def view_block_day(hours: list, tz):
    daytime = [h for h in hours if 6 <= local(h.time, tz).hour <= 20]
    blocks = [b for b in map(view_block, daytime) if b]
    if not daytime or len(blocks) * 2 <= len(daytime):
        return None
    counts = {k: sum(b.kind == k for b in blocks) for k in ("precipitation", "low", "overcast")}
    best = max(counts, key=lambda k: counts[k])
    murky = [b.meters for b in blocks if b.kind == "visibility"]
    return _block("visibility", min(murky)) if len(murky) > counts[best] else _block(best)


def air_days(hours: list, now: float, tz) -> list:
    """Je Tag ab heute (06–20 Uhr): Staub nach dem Höchstwert, sonst mittlere Trübung."""
    today = start_of_day(now, tz)
    grouped: dict = {}
    for h in hours:
        if h.time >= today and 6 <= local(h.time, tz).hour <= 20:
            grouped.setdefault(start_of_day(h.time, tz), []).append(h)
    result = []
    for day in sorted(grouped):
        dust = max((h.dust for h in grouped[day] if h.dust is not None), default=None)
        depths = sorted(h.depth for h in grouped[day] if h.depth is not None)
        result.append((day, clarity(dust, depths[len(depths) // 2] if depths else None), dust))
    return result


# MARK: Himmel, Tau, Schnee

def sky_label(value: int) -> str:
    return ("Wenig Farbe" if value < 30 else "Etwas Farbe möglich" if value < 55
            else "Gute Chance" if value < 75 else "Feuerhimmel-Chance")


def sky_score(hour):
    """Chance auf Farbe bei Sonnenauf- oder -untergang: (Wert, Grund)."""
    upper, low = max(hour.clouds_high, hour.clouds_mid), hour.clouds_low
    if hour.precipitation >= 0.1:
        return 5, "Niederschlag"
    if low >= 85:
        return 15, "Tiefe Wolken verdecken den Horizont"
    if hour.clouds < 10:
        return 25, "Wolkenlos: klares Licht, wenig Farbe am Himmel"
    value = 25 + max(0, 50 * (1 - abs(upper - 50) / 50)) + (15 if low <= 20 else -25 if low >= 50 else 0)
    if hour.visibility is not None and hour.visibility > 20_000:
        value += 10
    if low >= 50:
        reason = "Viele tiefe Wolken am Horizont"
    elif 30 <= upper <= 75:
        reason = f"{percent(upper)} hohe/mittlere Wolken zum Anstrahlen"
    else:
        reason = "Hohe Wolken sehr dicht" if upper > 75 else "Wenige Wolken zum Anstrahlen"
    return rnd(min(100, max(0, value))), reason


LENS = ["Gering", "Möglich – Kamera akklimatisieren", "Hoch – Objektivheizung oder Tuch einpacken"]
SURFACE = {"none": "Kein Tau oder Reif", "dew": "Tau auf Gras und Flächen", "hoarfrost": "Raureif möglich"}


def dew_risk(hour):
    """(Beschlag 0–2, none/dew/hoarfrost)."""
    lens = 2 if hour.spread < 1 else 1 if hour.spread < 2 else 0
    radiative = hour.clouds < 40 and hour.wind < 2.5 and hour.spread < 2
    return lens, ("none" if not radiative else "hoarfrost" if hour.temperature <= 0.5 else "dew")


def snow_line(hours: list, elevation: float):
    """Schneefallgrenze während der Niederschlagsstunden, auf 100 m gerundet."""
    lines = [h.snow_line for h in hours if h.precipitation >= 0.2 and h.snow_line is not None]
    if not lines:
        return None
    low, high = rnd(min(lines) / 100) * 100, rnd(max(lines) / 100) * 100
    if high <= elevation - 100:
        verdict = "Am Ort Schnee"
    elif low >= elevation + 100:
        verdict = "Am Ort Regen, Schnee erst weiter oben"
    else:
        verdict = "Am Ort Schnee oder Regen, Grenze liegt in Ortshöhe"
    return {"low": low, "high": high, "range": f"{f0(low)} m" if low == high else f"{f0(low)}–{f0(high)} m",
            "verdict": verdict}


def fresh_snow(fc, sunrise: float, now: float):
    """Fotochance „frisch verschneit“: über Nacht Neuschnee (ab 1 cm)."""
    amount = sum(h.snowfall for h in fc.hourly if sunrise - 18 * 3600 <= h.time < sunrise)
    if same_day(sunrise, now, fc.tz):
        day = fc.day_of(sunrise)
        if day and day.snow is not None:
            amount += max(0, day.snow - sum(h.snowfall for h in fc.hours_on(sunrise)))
    hour = fc.hour_at(sunrise) or next((h for h in fc.hourly if h.time >= sunrise), None)
    if amount < 1 or hour is None:
        return None
    value = 35 + min(30, amount * 6)
    if hour.kind in ("snow", "mixed"):
        value, reason = min(value, 35), "Schneit bei Sonnenaufgang noch – stimmungsvoll, aber wenig Licht"
    elif hour.clouds <= 40:
        value, reason = value + 25, "Klart auf: frischer Schnee im ersten Licht"
    elif hour.clouds >= 85:
        value, reason = value - 20, "Bleibt bedeckt: weiches, flaches Licht"
    else:
        reason = "Aufgelockert bewölkt"
    if hour.temperature > 2:
        value -= 15
    return SimpleNamespace(time=sunrise, amount=amount, value=rnd(min(100, max(0, value))), reason=reason,
                           depth=None if hour.snow_depth is None else hour.snow_depth * 100)


# MARK: Nächster Morgen

def next_morning(fc, latitude: float, longitude: float, now: float):
    """Heute bis 2 h nach Sonnenaufgang, danach morgen; Stunden von 3 h vor bis 2 h nach Sonnenaufgang."""
    day, light = now, astro.light_times(now, latitude, longitude, fc.tz)
    if light.sunrise is None or now >= light.sunrise + 7200:
        day = add_days(now, 1, fc.tz)
        light = astro.light_times(day, latitude, longitude, fc.tz)
    sunrise = light.sunrise or start_of_day(day, fc.tz) + 7 * 3600
    return SimpleNamespace(day=day, light=light,
                           hours=[h for h in fc.hourly if sunrise - 3 * 3600 <= h.time <= sunrise + 2 * 3600])


# MARK: Astro und Nordlicht

def astro_windows(fc, latitude: float, longitude: float, start: float, end: float) -> list:
    """Sonne unter −18°, unter 25 % Wolken, Mond unter dem Horizont oder unter 30 % beleuchtet; ab 30 Minuten."""
    windows, current, t = [], None, start
    while t < end:
        hour = fc.hour_at(t)
        dark = False
        if hour is not None and hour.clouds < 25 and astro.sun(t, latitude, longitude)[0] < -18:
            moon = astro.moon(t, latitude, longitude)
            dark = moon.altitude < 0 or moon.illumination < 0.3
        if dark:
            core = astro.galactic_center(t, latitude, longitude) >= 10
            if current is None:
                current = {"start": t, "end": t + 900, "milky_way": core}
                windows.append(current)
            current["end"] = t + 900
            current["milky_way"] = current["milky_way"] or core
        else:
            current = None
        t += 900
    return [w for w in windows if w["end"] - w["start"] >= 1800]


def geomagnetic_latitude(latitude: float, longitude: float) -> float:
    value = (sin(rad(latitude)) * sin(rad(80.8))
             + cos(rad(latitude)) * cos(rad(80.8)) * cos(rad(longitude + 72.6)))
    return degrees(asin(max(-1, min(1, value))))


def required_kp(latitude: float, longitude: float) -> float:
    return max(0, (72.5 - geomagnetic_latitude(latitude, longitude)) / 3.1)


def aurora(fc, kp: list | None, latitude: float, longitude: float, now: float, hours: float = 36):
    if not kp:
        return None
    required = required_kp(latitude, longitude)
    dark, windows = [], []
    for h in fc.hourly:
        if h.time + 3600 <= now or h.time >= now + hours * 3600:
            continue
        values = [s.kp for s in kp if s.end > h.time and s.start < h.time + 3600]
        if not values or astro.sun(h.time + 1800, latitude, longitude)[0] >= -12:
            continue
        value = max(values)
        dark.append(value)
        if value < required or h.clouds > 60:
            continue
        if windows and windows[-1]["end"] == h.time:
            windows[-1]["end"] = h.time + 3600
            windows[-1]["kp"] = max(windows[-1]["kp"], value)
        else:
            windows.append({"start": max(h.time, now), "end": h.time + 3600, "kp": value})
    for w in windows:
        w["strong"] = w["kp"] >= required + 1
    return SimpleNamespace(required=required, max_kp=max(dark, default=None), windows=windows)
