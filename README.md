# FMFOTO Weather für Home Assistant

Das Wetter der iOS-App FMFOTO Weather als Integration: Wetter, Grünland, Föhn, Nebel, Licht, Astro und Schnee, mit eigenen Karten im Glow-Stil. Ohne Konto und ohne Schlüssel.

## Installieren

1. HACS öffnen, ⋮ → **Benutzerdefinierte Repositories** → `https://github.com/cortress/HAWeather`, Typ **Integration**.
2. **FMFOTO Weather** herunterladen und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → FMFOTO Weather**. Vorgeschlagen wird der Standort von Home Assistant.

Die Karten lädt die Integration selbst, eine Ressource ist nicht nötig. Nach dem ersten Start die Seite einmal neu laden.

## Entitäten

- `weather.…` mit Tages- und Stundenvorhersage
- rund 85 Sensoren (Temperatur, Wind, Wolken nach Höhe, Schneefallgrenze, Föhn, Grünland, Nebel, Licht, Mond, Nordlicht, Tau …)
- 7 Ja/Nein-Sensoren, z. B. „Föhn aktiv“

Neue Werte kommen alle 15 Minuten.

## Karten

| Karte | Inhalt |
| --- | --- |
| `custom:fmfoto-wetter-jetzt` | Jetzt |
| `custom:fmfoto-wetter-regen` | Nächste 2 Stunden |
| `custom:fmfoto-wetter-stunden` | Stündlich |
| `custom:fmfoto-wetter-temperatur` | Temperatur, gefühlt, Windchill, Taupunkt |
| `custom:fmfoto-wetter-niederschlag` | Regen, Schnee, Schneefallgrenze |
| `custom:fmfoto-wetter-wolken` | Wolken nach Höhe |
| `custom:fmfoto-wetter-foehn` | Föhn (nur sichtbar, wenn welcher kommt) |
| `custom:fmfoto-wetter-gruenland` | Mähen, Gülle, Boden für 3 Tage |
| `custom:fmfoto-wetter-tage` | 10 Tage, antippen für Details |
| `custom:fmfoto-wetter-chancen` | Fotochancen |
| `custom:fmfoto-wetter-nebel` | Nebel & Wolkenmeer |
| `custom:fmfoto-wetter-licht` | Goldene und blaue Stunde |
| `custom:fmfoto-wetter-luft` | Luft & Fernsicht |
| `custom:fmfoto-wetter-astro` | Mond, Sternenhimmel, Nordlicht |
| `custom:fmfoto-wetter-tau` | Tau & Beschlag |
| `custom:fmfoto-wetter-schnee` | Frisch verschneit (nur sichtbar bei Neuschnee) |

Bei mehreren Orten wählt `entry_id` den Ort. Diagramme: mit Finger oder Maus darüberziehen zum Ablesen.

## Datenquellen

- [Open-Meteo](https://open-meteo.com) (CC BY 4.0), Luftqualität aus Copernicus/CAMS
- Kp-Prognose: [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov)

Die Werte sind Modellrechnungen und ersetzen keine amtliche Wetterwarnung.
