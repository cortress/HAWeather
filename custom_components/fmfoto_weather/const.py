"""Konstanten."""
from datetime import timedelta

DOMAIN = "fmfoto_weather"
DEFAULT_NAME = "FMFOTO Wetter"
ATTRIBUTION = "Open-Meteo.com (CC BY 4.0), CAMS/Copernicus, NOAA SWPC"

UPDATE_INTERVAL = timedelta(minutes=15)
# Staub, Kp und Föhndruck ändern sich langsam
SIDE_INTERVAL = 55 * 60
# So lange gilt die letzte Vorhersage weiter, wenn der Dienst nicht antwortet
MAX_AGE = 3 * 3600

URL_BASE = "/fmfoto_weather"


def signal(entry_id: str) -> str:
    """Signal „neuer Bericht“ für die Karten."""
    return f"{DOMAIN}_report_{entry_id}"
