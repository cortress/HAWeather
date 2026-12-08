"""Grünland: Mähen, Gülle, Graswachstum und Abtrocknung der nächsten 3 Tage (Port von Grassland.swift)."""
from __future__ import annotations

from .scoring import snow_line
from .util import day_name, f0, hh, local, num, percent, same_day, start_of_day, temp, wind

MOWING = {"hay": "Heuwetter", "silage": "Silage", "fresh": "Grünfutter", "no": "Nicht mähen", "dormant": "Keine Mahd"}
SLURRY = ["Gülle ja", "Gülle bedingt", "Keine Gülle"]
GROWTH = {"dormant": "Vegetationsruhe", "slow": "wächst langsam", "growing": "wächst"}


def is_winter(t, latitude, tz):
    month = local(t, tz).month
    return month in (11, 12, 1, 2, 3) if latitude >= 0 else 5 <= month <= 9


def closed_period(t, latitude, tz):
    """Sperrfrist Österreich (NAPV § 2 Abs. 2): 30. November bis 15. Februar."""
    d = local(t, tz)
    return latitude >= 0 and (d.month in (12, 1) or (d.month == 11 and d.day >= 30) or (d.month == 2 and d.day <= 15))


def limited_period(t, latitude, tz):
    """1. Oktober bis 29. November: höchstens 60 kg N/ha (NAPV § 7 Abs. 3 Z 2)."""
    d = local(t, tz)
    return latitude >= 0 and (d.month == 10 or (d.month == 11 and d.day <= 29))


def is_dry(i, hours):
    h = hours[i]
    if h.precipitation >= 0.1 or (h.probability or 0) >= 40 or h.humidity >= 90:
        return False
    return all(p.precipitation < 0.2 for p in hours[max(0, i - 2):i])


def is_dry_day(day, dry, daylight):
    if day.rain >= 1 or (day.probability or 0) > 40:
        return False
    return not daylight or len(dry) >= min(5, len(daylight))


def compute(fc, latitude, now):
    tz = fc.tz
    today = start_of_day(now, tz)
    days = [d for d in fc.daily if d.date >= today or same_day(d.date, now, tz)]

    def daylight_of(day):
        result = []
        for i, h in enumerate(fc.hourly):
            if not same_day(h.time, day.date, tz) or h.time + 3600 <= now:
                continue
            if day.sunrise and day.sunset:
                if day.sunrise <= h.time + 1800 <= day.sunset:
                    result.append(i)
            elif h.is_day:
                result.append(i)
        return result

    daylight = [daylight_of(d) for d in days]
    dry = [[i for i in idx if is_dry(i, fc.hourly)] for idx in daylight]
    dry_day = [is_dry_day(d, a, b) for d, a, b in zip(days, dry, daylight)]

    result = []
    for i, day in enumerate(days):
        if len(result) == 3:
            break
        # Heute zählt nur, solange noch mindestens 2 Stunden Tageslicht übrig sind
        if same_day(day.date, now, tz) and (day.sunset - now < 7200 if day.sunset else len(daylight[i]) < 2):
            continue
        run = 0
        for flag in dry_day[i:]:
            if not flag:
                break
            run += 1
        result.append(_assess(fc, day, days[i + 1] if i + 1 < len(days) else None, daylight[i], dry[i], dry_day[i],
                              run, latitude, now))
    return result


def _assess(fc, day, following, daylight, dry, dry_today, dry_ahead, latitude, now):
    tz, hours = fc.tz, fc.hours_on(day.date)
    best, run = [], []
    for i in dry:
        if run and i != run[-1] + 1:
            run = []
        run.append(i)
        if len(run) > len(best):
            best = list(run)
    window = [fc.hourly[best[0]].time, fc.hourly[best[-1]].time + 3600] if best else None

    soils = [h.soil for h in hours if h.soil is not None]
    soil = sum(soils) / len(soils) if soils else None
    base = soil if soil is not None else (day.high + day.low) / 2
    growth = "dormant" if base < 5 else "slow" if base < 8 else "growing"
    depth = max((h.snow_depth * 100 for h in hours if h.snow_depth is not None), default=None)
    snow = day.snow or 0
    covered = (depth or 0) >= 1 or snow >= 1
    winter = is_winter(day.date, latitude, tz)
    et = day.et0

    if covered:
        mowing, why = "dormant", "Schnee am Boden"
    elif growth == "dormant":
        mowing, why = "dormant", f"Boden {temp(soil if soil is not None else day.low)} – Gras wächst kaum"
    elif not dry_today:
        mowing = "no"
        if day.rain >= 1:
            why = f"Regen {num(day.rain)} mm"
        elif (day.probability or 0) > 40:
            why = f"Regen {percent(day.probability)}"
        else:
            why = f"Nur {len(dry)} h taufrei und trocken"
    elif dry_ahead >= (3 if (2.5 if et is None else et) >= 2.5 else 4):
        mowing, why = "hay", f"{dry_ahead} Tage trocken"
    elif dry_ahead >= 2:
        mowing, why = "silage", f"{dry_ahead} Tage trocken, fürs Heu zu kurz"
    else:
        mowing, why = "fresh", "Morgen nicht trocken"

    frozen = (soil is not None and soil <= 0) or day.high <= 0
    wettest = max(day.rain, following.rain if following else 0)
    if closed_period(day.date, latitude, tz):
        slurry, slurry_why = 2, "Sperrfrist bis 15. Februar"
    elif covered:
        slurry, slurry_why = 2, "Schnee am Boden"
    elif frozen:
        slurry, slurry_why = 2, "Boden gefroren"
    elif wettest >= 15:
        slurry, slurry_why = 2, f"Starkregen {f0(wettest)} mm – Abschwemmung, Boden nass"
    elif wettest >= 8:
        slurry, slurry_why = 1, f"Viel Regen folgt ({f0(wettest)} mm)"
    elif day.gusts >= 12:
        slurry, slurry_why = 1, f"Böen {wind(day.gusts)}"
    elif limited_period(day.date, latitude, tz):
        slurry, slurry_why = 1, "Bis 29. Nov. höchstens 60 kg N/ha"
    elif day.high >= 25 and (day.sunshine or 0) >= 8 * 3600:
        slurry, slurry_why = 1, "Heiß und sonnig: Ammoniakverluste"
    elif wettest >= 1:
        slurry, slurry_why = 0, "Leichter Regen arbeitet ein"
    elif day.high < 15:
        slurry, slurry_why = 0, "Kühl, wenig Verluste"
    else:
        slurry, slurry_why = 0, "Trocken – am besten abends"

    drying = None if et is None else ("sehr gut" if et >= 3.5 else "gut" if et >= 2 else "mäßig" if et >= 1 else "gering")
    return {
        "date": day.date, "title": day_name(day.date, now, tz), "code": day.code, "high": day.high, "low": day.low,
        "rain": day.rain, "probability": day.probability, "snow": snow, "snow_depth": depth, "window": window,
        "window_text": f"{hh(window[0], tz)}–{hh(window[1], tz)} Uhr" if window else None,
        "dry_hours": len(dry), "daylight_hours": len(daylight), "dry_days": dry_ahead, "gusts": day.gusts, "et0": et,
        "drying": drying, "sunshine": None if day.sunshine is None else day.sunshine / 3600, "soil": soil,
        "growth": growth, "growth_text": GROWTH[growth], "mowing": mowing, "mowing_text": MOWING[mowing],
        "mowing_reason": why, "slurry": slurry, "slurry_text": SLURRY[slurry], "slurry_reason": slurry_why,
        "snow_line": snow_line(hours, fc.elevation) if winter or snow > 0 else None, "winter": winter,
        "frost": day.low <= 0, "ground_frost": day.low <= 3,
    }
