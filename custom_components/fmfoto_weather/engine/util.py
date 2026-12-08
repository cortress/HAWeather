"""Zahlen- und Zeitformate (entspricht Fmt in der App). Zeiten sind Unix-Sekunden, angezeigt in der Zeitzone des Orts."""
from __future__ import annotations

from datetime import datetime, timedelta
import math

WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Jän.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]


def rnd(value: float) -> int:
    """Kaufmännisch runden wie Swift .rounded() (Python rundet sonst auf die gerade Zahl)."""
    return int(math.floor(abs(value) + 0.5)) * (1 if value >= 0 else -1)


def f0(value: float) -> str:
    return f"{rnd(value):,}".replace(",", ".")


def f1(value: float) -> str:
    tenths = rnd(value * 10)
    sign = "-" if tenths < 0 else ""
    whole, rest = divmod(abs(tenths), 10)
    return f"{sign}{whole:,}".replace(",", ".") + f",{rest}"


def num(value: float) -> str:
    return f0(value) if abs(value - rnd(value)) < 0.05 else f1(value)


def temp(value: float) -> str:
    return f0(value) + "°"


def percent(value: float) -> str:
    return f0(value) + " %"


def wind(value: float) -> str:
    return f0(value) + " m/s"


def distance(meters: float) -> str:
    if meters >= 10_000:
        return f0(meters / 1000) + " km"
    return f1(meters / 1000) + " km" if meters >= 1000 else f0(meters) + " m"


def compass(degrees: float) -> str:
    return ["N", "NO", "O", "SO", "S", "SW", "W", "NW"][rnd((degrees % 360) / 45) % 8]


def local(t: float, tz) -> datetime:
    return datetime.fromtimestamp(t, tz)


def date_of(t: float, tz):
    return local(t, tz).date()


def same_day(a: float, b: float, tz) -> bool:
    return date_of(a, tz) == date_of(b, tz)


def start_of_day(t: float, tz) -> float:
    d = local(t, tz)
    return datetime(d.year, d.month, d.day, tzinfo=tz).timestamp()


def add_days(t: float, days: int, tz) -> float:
    """Kalendertage weiter, Uhrzeit bleibt (auch über die Zeitumstellung)."""
    return (local(t, tz) + timedelta(days=days)).timestamp()


def hhmm(t: float, tz) -> str:
    return local(t, tz).strftime("%H:%M")


def hh(t: float, tz) -> str:
    return local(t, tz).strftime("%H")


def weekday(t: float, tz) -> str:
    return WEEKDAYS[local(t, tz).weekday()]


def short_date(t: float, tz, now: float | None = None) -> str:
    d = local(t, tz)
    text = f"{WEEKDAYS[d.weekday()]}., {d.day}. {MONTHS[d.month - 1]}"
    if now is not None and local(now, tz).year != d.year:
        text += f" {d.year}"
    return text


def countdown(t: float, now: float) -> str:
    hours = (t - now) / 3600
    if hours < 1:
        return f"in {f0(max(1, hours * 60))} min"
    if hours < 36:
        return f"in {f0(hours)} h"
    return f"in {rnd(hours / 24)} Tagen"


def day_name(t: float, now: float, tz) -> str:
    if same_day(t, now, tz):
        return "Heute"
    return "Morgen" if same_day(t, add_days(now, 1, tz), tz) else weekday(t, tz)


def when(t: float, now: float, tz) -> str:
    return f"{day_name(t, now, tz)} {hhmm(t, tz)}"
