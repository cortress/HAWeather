"""Gemeinsame Basis der Entitäten."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN
from .coordinator import FmfotoCoordinator


def device_info(coordinator: FmfotoCoordinator) -> DeviceInfo:
    entry = coordinator.config_entry
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="FMFOTO",
                      model="FMFOTO Weather", entry_type=DeviceEntryType.SERVICE)


class FmfotoEntity(CoordinatorEntity[FmfotoCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: FmfotoCoordinator, description) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(coordinator)
