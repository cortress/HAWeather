"""Lädt echte Daten (Standard: Innsbruck) und legt den Bericht als JSON ab – für Vorschau und Vergleich.

Aufruf: python3 tests/fetch_live.py [Breite Länge]
"""
import json
import pathlib
import subprocess
import sys
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components" / "fmfoto_weather"))
from engine import models, report, scoring  # noqa: E402

lat, lon = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (47.26, 11.39)
OUT = ROOT / "tests" / "live"
OUT.mkdir(exist_ok=True)


def get(name, url, params=None):
    full = url + ("?" + urllib.parse.urlencode(params, safe=",") if params else "")
    raw = subprocess.run(["curl", "-sSf", full], check=True, capture_output=True).stdout
    (OUT / f"{name}.json").write_bytes(raw)
    return json.loads(raw)


now = int(time.time())
region = scoring.foehn_region(lat, lon)
fc = models.parse_forecast(get("forecast", models.FORECAST_URL, models.forecast_params(lat, lon)), now)
air = models.parse_air(get("air", models.AIR_URL, models.air_params(lat, lon)))
kp = models.parse_kp(get("kp", models.KP_URL))
foehn = models.parse_foehn(get("foehn", models.FORECAST_URL, models.foehn_params(region))) if region else None
start = time.time()
result = report.build(fc, lat, lon, now, kp=kp, air=air, foehn=foehn, region=region, name="Vorschau")
(OUT / "report.json").write_text(json.dumps(result, ensure_ascii=False))
(OUT / "meta.json").write_text(json.dumps({"lat": lat, "lon": lon, "now": now}))
print(f"{time.time() - start:.2f} s, {len(json.dumps(result)) // 1024} KB")
