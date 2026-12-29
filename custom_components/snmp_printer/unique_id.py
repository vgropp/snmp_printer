"""Stable IDs for printers, also for those without a serial number (issue #34)."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def get_printer_id(info: dict[str, Any], host: str, saved_id: str | None = None) -> str:
    """Return the ID that the device and all entities of a printer are based on.

    The saved ID of the config entry keeps it stable if the printer does not report
    its serial number once, or gets another address.
    """
    return info.get("serial_number") or saved_id or info.get("mac_address") or host


@callback
def async_update_ids(
    hass: HomeAssistant, entry: ConfigEntry, info: dict[str, Any]
) -> None:
    """Save the printer ID and convert entities and devices with a substitute ID.

    Older versions used "None" without a serial number. The MAC address and the host
    are replaced if the printer reports its serial number later.
    """
    host = entry.data[CONF_HOST]
    printer_id = get_printer_id(info, host, entry.unique_id)
    entries = hass.config_entries
    if entry.unique_id != printer_id and not entries.async_entry_for_domain_unique_id(
        DOMAIN, printer_id
    ):
        entries.async_update_entry(entry, unique_id=printer_id)

    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    for old_id in (None, info.get("mac_address"), host):
        if old_id == printer_id:
            continue
        for entity in er.async_entries_for_config_entry(entities, entry.entry_id):
            if not entity.unique_id.startswith(f"{old_id}_"):
                continue
            unique_id = printer_id + entity.unique_id.removeprefix(str(old_id))
            if not entities.async_get_entity_id(entity.domain, DOMAIN, unique_id):
                entities.async_update_entity(entity.entity_id, new_unique_id=unique_id)

        for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
            if (DOMAIN, old_id) not in device.identifiers:
                continue
            try:
                devices.async_update_device(
                    device.id, new_identifiers={(DOMAIN, printer_id)}
                )
            except dr.DeviceIdentifierCollisionError:
                _LOGGER.debug("Printer %s: device exists already, keeping both", host)
