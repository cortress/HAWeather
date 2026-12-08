"""Liefert den Karten den ganzen Bericht, ohne ihn in Zustandsattributen (und damit in der Datenbank) abzulegen."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, signal


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)


@websocket_api.websocket_command({
    vol.Required("type"): "fmfoto_weather/subscribe",
    vol.Optional("entry_id"): str,
})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Bericht jetzt und bei jeder Aktualisierung. Ohne entry_id der erste eingerichtete Ort."""
    entries = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
    if wanted := msg.get("entry_id"):
        entries = [e for e in entries if e.entry_id == wanted]
    if not entries:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "FMFOTO Weather ist nicht eingerichtet")
        return
    entry = entries[0]

    @callback
    def send(data: dict[str, Any]) -> None:
        connection.send_event(msg["id"], data)

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, signal(entry.entry_id), send)
    connection.send_result(msg["id"])
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is not None and coordinator.data:
        send(coordinator.data)
