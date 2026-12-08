"""Baut aus allen Daten einen Bericht (reines JSON) für Sensoren und Karten."""
from __future__ import annotations

from . import astro, grassland, moon, scoring as s
from .models import condition, title
from .util import add_days, f0, f1, hhmm, num, rnd, same_day, short_date, countdown, weekday, when


def _top(value: float) -> str:
    return f"{f0(rnd(value / 50) * 50)} m"


def _r(value, digits=1):
    return None if value is None else round(value, digits)


def build(fc, latitude: float, longitude: float, now: float, *, kp=None, air=None, foehn=None, region=None,
          name: str = "") -> dict:
    """fc = Vorhersage; kp, air, foehn = Listen oder None, wenn die Quelle gerade fehlt."""
    tz, cur = fc.tz, fc.current
    fog = s.fog_scores(fc)
    fog_at = {f.time: f for f in fog}
    hour = fc.hour_at(now) or fc.hourly[0]
    today = fc.day_of(now)

    hours = [{
        "t": h.time, "temp": h.temperature, "feels": h.apparent, "chill": _r(h.wind_chill), "dew": h.dew_point,
        "hum": h.humidity, "pp": h.probability, "mm": h.precipitation, "snow": h.snowfall,
        "sw": _r(h.snow_water, 2), "kind": h.kind, "code": h.code, "cond": condition(h.code, h.is_day),
        "cl": h.clouds, "c_low": h.clouds_low, "c_mid": h.clouds_mid, "c_high": h.clouds_high, "vis": h.visibility,
        "wind": h.wind, "dir": h.wind_direction, "gust": h.gusts, "hpa": h.pressure, "day": h.is_day,
        "line": h.snow_line, "fog": fog_at[h.time].value,
    } for h in fc.hourly]

    days = []
    for d in fc.daily:
        line = s.snow_line(fc.hours_on(d.date), fc.elevation)
        show = line and ((d.snow or 0) >= 0.1 or line["low"] < fc.elevation + 1000)
        days.append({
            "t": d.date, "label": "Heute" if same_day(d.date, now, tz) else weekday(d.date, tz), "code": d.code,
            "cond": condition(d.code), "title": title(d.code), "high": d.high, "low": d.low, "mm": d.rain,
            "pp": d.probability, "wind": d.wind, "gust": d.gusts, "sunrise": d.sunrise, "sunset": d.sunset,
            "snow": d.snow, "et0": d.et0, "sun": None if d.sunshine is None else _r(d.sunshine / 3600),
            "line": line if show else None,
        })

    inv_now = s.inversion(hour, fc.elevation)
    report = {
        "name": name, "now": now, "fetched": fc.fetched_at, "tz": tz.key, "elevation": fc.elevation,
        "current": {
            "t": cur.time, "temp": cur.temperature, "feels": cur.apparent, "chill": _r(cur.wind_chill),
            "hum": cur.humidity, "dew": cur.dew_point, "spread": _r(cur.temperature - cur.dew_point),
            "code": cur.code, "title": title(cur.code), "cond": condition(cur.code, cur.is_day), "cl": cur.clouds,
            "wind": cur.wind, "dir": cur.wind_direction, "gust": cur.gusts, "mm": cur.precipitation,
            "day": cur.is_day, "c_low": hour.clouds_low, "c_mid": hour.clouds_mid, "c_high": hour.clouds_high,
            "vis": hour.visibility, "hpa": hour.pressure, "wind80": hour.wind80, "wind120": hour.wind120,
            "freezing": hour.freezing_level, "line": hour.snow_line,
            "snow_depth": None if hour.snow_depth is None else _r(hour.snow_depth * 100), "soil": hour.soil,
            "fog": fog_at[hour.time].value, "inversion": inv_now.label if inv_now else "Normale Schichtung",
            "inversion_top": _r(inv_now.top, 0) if inv_now else None,
            "inversion_strength": _r(inv_now.strength) if inv_now else None,
            "high": today.high if today else None, "low": today.low if today else None,
        },
        "hours": hours, "days": days, "nights": fc.nights(fc.hourly[0].time, fc.hourly[-1].time),
        "snow_line": s.snow_line(fc.upcoming(now)[:24], fc.elevation),
        "rain": _rain(fc, now), "foehn": _foehn(foehn, region, latitude, now, tz),
        "grassland": grassland.compute(fc, latitude, now), "air": _air(air, fc, now),
    }
    report.update(_photo(fc, fog, fog_at, hour, latitude, longitude, now, kp))
    return report


def _rain(fc, now):
    o = s.rain_outlook(fc.minutely, fc.current.temperature, now, fc.tz)
    return o and {
        "state": o.state, "headline": o.headline, "snow": o.snow, "start": o.start, "stop": o.stop, "end": o.end,
        "slots": [{"t": x.time, "mm": x.precipitation, "snow": x.snowfall} for x in o.slots],
    }


def _foehn(hours, region, latitude, now, tz):
    if not hours or region is None:
        return None
    current = next((h for h in reversed(hours) if h.time <= now < h.time + 3600), None)
    state = s.foehn_state(current.difference, region, latitude) if current else None
    episodes = s.foehn_episodes(hours, region, latitude, now)

    def at(t):
        return ("" if same_day(t, now, tz) else weekday(t, tz) + " ") + hhmm(t, tz)

    result = []
    for e in episodes:
        span = f"jetzt bis ca. {at(e.end)}" if e.start <= now else f"{at(e.start)} – {at(e.end)}"
        strength = s.foehn_strength(e.peak)
        result.append({"start": e.start, "end": e.end, "south": e.south, "lee": e.lee, "strength": strength,
                       "peak": _r(e.peak), "headline": f"{e.name}, {s.FOEHN_STRENGTHS[strength]}: {span}"})
    text = None
    if result:
        text = ("Föhnfenster: trockene, sehr klare Luft und weite Fernsicht, oft Föhnwolken (Linsen) über den Kämmen. "
                "In Tälern und hinter Graten kräftige Böen." if result[0]["lee"] else
                "Der Ort liegt auf der Stauseite: Wolken, Nebel an den Hängen und Niederschlag, am Hauptkamm die Föhnmauer.")
    return {
        "difference": _r(current.difference) if current else None,
        "state": ("Kein Föhn" if state.strength == 0 else f"{state.name}, {s.FOEHN_STRENGTHS[state.strength]}") if state else None,
        "active": bool(state and state.strength > 0 and state.lee), "pair": f"{region.south.name}–{region.north.name}",
        "south": region.south.name, "north": region.north.name, "divide": region.divide,
        "place_north": latitude >= region.divide, "episodes": result, "text": text,
        "hours": [{"t": h.time, "d": _r(h.difference)} for h in hours if h.time + 3600 > now and h.time < now + 48 * 3600],
    }


def _air(hours, fc, now):
    if not hours:
        return None
    current = next((h for h in reversed(hours) if h.time <= now < h.time + 3600), None)
    result = {"now": None, "days": []}
    if current:
        level = s.clarity(current.dust, current.depth)
        hour = fc.hour_at(now)
        # Saubere Luft nützt nichts unter Regen oder tiefen Wolken; Dunst und Staub bleiben die Hauptaussage
        block = s.view_block(hour) if hour and level <= s.VERY_CLEAR else None
        name, _, icon, tip = s.CLARITY[level]
        if block:
            tip = ("Die Luft selbst ist sehr sauber: Sobald es aufreißt, gibt es weite Fernsicht und satte Farben."
                   if level == s.VERY_CLEAR else "Wolken und Wetter bestimmen die Sicht, nicht die Luft.")
        result["now"] = {"level": level, "clarity": name, "title": block.title if block else name,
                         "icon": block.icon if block else icon, "blocked": block is not None, "tip": tip,
                         "dust": current.dust, "aod": current.depth}
    for day, level, dust in s.air_days(hours, now, fc.tz):
        block = s.view_block_day(fc.hours_on(day), fc.tz) if level <= s.VERY_CLEAR else None
        result["days"].append({"t": day, "label": "Heute" if same_day(day, now, fc.tz) else weekday(day, fc.tz),
                               "level": level, "dust": dust, "icon": block.icon if block else s.CLARITY[level][2],
                               "text": block.short if block else s.CLARITY[level][1], "blocked": block is not None})
    return result


def _photo(fc, fog, fog_at, hour, lat, lon, now, kp):
    tz = fc.tz
    morning = s.next_morning(fc, lat, lon, now)
    is_today = same_day(morning.day, now, tz)
    prefix = "Heute früh" if is_today else "Morgen früh"
    times = {h.time for h in morning.hours}
    best_fog = max((f for f in fog if f.time in times), key=lambda f: f.value, default=None)
    seas = [s.sea_of_clouds(h, fog_at[h.time].value, fc.elevation) for h in morning.hours]
    sea = max(seas, key=lambda x: x.chance, default=None)
    snow = s.fresh_snow(fc, morning.light.sunrise, now) if morning.light.sunrise else None

    def sky(t):
        h = fc.hour_at(t)
        if h is None:
            return None
        value, reason = s.sky_score(h)
        return {"t": t, "value": value, "reason": reason, "label": s.sky_label(value)}

    tomorrow = add_days(now, 1, tz)
    lights = [astro.light_times(now, lat, lon, tz), astro.light_times(tomorrow, lat, lon, tz)]
    light = [{**vars(l), "sky_sunrise": sky(l.sunrise), "sky_sunset": sky(l.sunset)} for l in lights]
    next_sunset = next((l.sunset for l in lights if l.sunset and l.sunset > now), None)
    sky_rise, sky_set = sky(morning.light.sunrise), sky(next_sunset)

    windows = s.astro_windows(fc, lat, lon, now, now + 36 * 3600)
    for w in windows:
        w["text"] = f"{when(w['start'], now, tz)} – {hhmm(w['end'], tz)}"
    aurora = s.aurora(fc, kp, lat, lon, now)
    for w in aurora.windows if aurora else []:
        w["text"] = f"{when(w['start'], now, tz)} – {hhmm(w['end'], tz)}"
    moon_part = _moon(lat, lon, now, tz)

    # Nebel & Wolkenmeer
    fog_value, chance = best_fog.value if best_fog else 0, sea.chance if sea else 0
    top = sea.inversion.top if sea and sea.inversion else None
    if chance >= 40 and top is not None:
        headline = f"Wolkenmeer möglich: Nebel bis ca. {_top(top)}, darüber Sonne. Standpunkt oberhalb wählen."
    elif fog_value >= 50:
        headline = "Nebel im Tal wahrscheinlich – stimmungsvoll im Tal, oben eher kein Wolkenmeer."
    elif fog_value >= 25:
        headline = "Dunst oder einzelne Nebelbänke möglich."
    else:
        headline = "Kein Nebel erwartet – klare Sicht."
    ph = next((h for h in morning.hours if sea and h.time == sea.time), None) or fc.hourly[0]
    inv = s.inversion(ph, fc.elevation)
    mist = {
        "title": prefix, "headline": headline, "fog": fog_value, "fog_label": best_fog.label if best_fog else None,
        "fog_time": best_fog.time if best_fog else None, "sea": chance, "sea_label": sea.label if sea else None,
        "top": rnd(top / 50) * 50 if top is not None else None,
        "diagram_top": top if chance >= 20 or fog_value >= 50 else None,
        "reasons": [{"text": t, "points": p} for t, p in (best_fog.reasons if best_fog else [])],
        "profile": {
            "label": inv.label if inv else "Normale Schichtung", "top": inv.top if inv else None,
            "points": [[fc.elevation, ph.temperature]] + sorted(
                [l.height, l.temperature] for l in ph.levels if fc.elevation + 30 < l.height < 3500),
            "text": (f"Bis ca. {_top(inv.top)} wird es nach oben nicht kälter. Nebel bleibt unter dieser Grenze." if inv
                     else "Die Temperatur nimmt normal mit der Höhe ab – Nebel kann sich nicht als Meer sammeln."),
        },
    }

    # Tau & Beschlag
    lens, _ = s.dew_risk(hour)
    surfaces = {s.dew_risk(h)[1] for h in morning.hours}
    surface = "hoarfrost" if "hoarfrost" in surfaces else "dew" if "dew" in surfaces else "none"
    dew = {"lens": lens, "lens_text": s.LENS[lens], "lens_short": ("Gering", "Möglich", "Hoch")[lens],
           "temp": hour.temperature, "dew": hour.dew_point, "spread": _r(hour.spread), "title": prefix,
           "surface": surface, "surface_text": s.SURFACE[surface]}

    snow_part = snow and {
        "title": prefix, "t": snow.time, "when": when(snow.time, now, tz), "amount": _r(snow.amount),
        "depth": _r(snow.depth), "value": snow.value, "reason": snow.reason,
        "line": s.snow_line([h for h in fc.hourly if snow.time - 18 * 3600 <= h.time < snow.time], fc.elevation),
    }

    # Übersicht Fotochancen
    items = []

    def add(key, t, icon, name, detail, value, badge):
        items.append({"key": key, "t": t, "when": when(t, now, tz), "icon": icon, "title": name, "detail": detail,
                      "value": value, "badge": badge})

    if sky_rise:
        add("sunrise", sky_rise["t"], "mdi:weather-sunset-up", "Morgenrot", sky_rise["reason"], sky_rise["value"], f"{sky_rise['value']} %")
    if best_fog:
        add("fog", best_fog.time, "mdi:weather-fog", "Nebel",
            f"{best_fog.label} – Zeit = am dichtesten" if fog_value >= 25 else "Kein Nebel erwartet", fog_value, f"{fog_value} %")
    if sea:
        detail = "Unwahrscheinlich" if chance < 20 else f"Obergrenze ≈ {_top(top)} · darüber stehen" if top is not None else sea.label
        add("sea", sea.time, "mdi:image-filter-hdr", "Wolkenmeer", detail, chance, f"{chance} %")
    if snow:
        add("snow", snow.time, "mdi:snowflake", "Frisch verschneit", f"{f0(snow.amount)} cm Neuschnee · {snow.reason}", snow.value, f"{snow.value} %")
    if sky_set:
        add("sunset", sky_set["t"], "mdi:weather-sunset-down", "Abendrot", sky_set["reason"], sky_set["value"], f"{sky_set['value']} %")
    if windows:
        w = windows[0]
        add("astro", w["start"], "mdi:creation", "Astro", f"Dunkel und klar bis {hhmm(w['end'], tz)}" + (" · Milchstraße" if w["milky_way"] else ""),
            80, f"{num(rnd((w['end'] - w['start']) / 1800) / 2)} h")
    else:
        add("astro", lights[0].dusk or now, "mdi:creation", "Astro", "Kein dunkles, klares Fenster · " + moon_part["day_phase"], 0, "Nein")
    if aurora and aurora.windows:
        w = aurora.windows[0]
        add("aurora", w["start"], "mdi:aurora", "Nordlicht",
            f"Kp bis {f1(w['kp'])}, nötig ≈ {f0(aurora.required)} · Blick nach Norden", 80 if w["strong"] else 50, f"Kp {f0(w['kp'])}")
    items.sort(key=lambda i: i["t"])

    return {
        "chances": items, "mist": mist, "light": light, "sky_sunrise": sky_rise, "sky_sunset": sky_set,
        "astro": {"windows": windows}, "moon": moon_part, "dew": dew, "snow": snow_part,
        "kp_now": next((k.kp for k in kp or [] if k.start <= now < k.end), None),
        "aurora": aurora and {
            "required": _r(aurora.required), "max_kp": _r(aurora.max_kp), "windows": aurora.windows,
            "possible": aurora.required <= 9,
            "text": ("Hier zu weit südlich – Nordlicht ist praktisch nicht zu sehen." if aurora.required > 9
                     else "Keine Chance in der nächsten Nacht" + (f" – Prognose bis Kp {f1(aurora.max_kp)}." if aurora.max_kp is not None else ".")
                     if not aurora.windows else None),
        },
    }


def _moon(lat, lon, now, tz):
    state = astro.moon(now, lat, lon)
    rise, set_ = astro.moon_rise_set(now, lat, lon, tz)
    name, icon = astro.phase_name(state.phase)
    noon_name, _ = astro.phase_name(astro.moon(astro.start_of_day(now, tz) + 12 * 3600, lat, lon).phase)
    phases = moon.upcoming(now, 4, tz)
    specials = []
    for e in (moon.next_eclipse(now), moon.next_supermoon(now)):
        if e and e.date != phases[0].date and all(e.date != x.date for x in specials):
            specials.append(e)

    def event(e):
        t = e.eclipse.maximum if e.eclipse else e.date
        out = {"t": t, "title": e.title, "subtitle": e.subtitle, "icon": "mdi:moon-full" if e.blood else moon.ICONS[e.phase],
               "special": e.special, "blood": e.blood, "date": short_date(t, tz, now), "time": hhmm(t, tz),
               "countdown": countdown(t, now), "eclipse": None}
        if e.eclipse:
            def span(r):
                return f"{hhmm(r[0], tz)}–{hhmm(r[1], tz)}"
            x = e.eclipse
            if x.total:
                text = f"Totalität {span(x.total)} · Kernschatten {span(x.partial or x.total)}"
            elif x.partial:
                text = f"Kernschatten {span(x.partial)} · {f0(x.magnitude * 100)} % bedeckt"
            else:
                text = f"Halbschatten {span(x.penumbral)}, kaum zu sehen"
            out["eclipse"] = {"text": text, "visible": moon.is_visible(x, lat, lon)}
        return out

    return {
        "phase": name, "icon": icon, "value": round(state.phase, 4), "illumination": rnd(state.illumination * 100),
        "age": _r(moon.age(now)), "distance": rnd(moon.distance(now) / 1000) * 1000, "rise": rise, "set": set_,
        "altitude": _r(state.altitude), "day_phase": noon_name, "next": event(phases[0]),
        "specials": [event(e) for e in sorted(specials, key=lambda e: e.date)],
        "phases": [{"t": e.date, "name": moon.NAMES[e.phase], "icon": moon.ICONS[e.phase], "date": short_date(e.date, tz),
                    "time": hhmm(e.date, tz)} for e in phases],
    }
