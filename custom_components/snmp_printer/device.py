"""Derive model and manufacturer of a printer from its SNMP system information."""

from __future__ import annotations

import re
from typing import Any

from .const import OKI_DESCRIPTION_PREFIX

# Searched for in this order
_MANUFACTURERS = (
    "Canon",
    "Epson",
    "Brother",
    "Lexmark",
    "Samsung",
    "Xerox",
    "Konica Minolta",
    "Kyocera",
    "OKI",
    "Panasonic",
    "Ricoh",
    "Sharp",
)


def _clean(text: str | None) -> str | None:
    """Return a readable text, or None if it is empty.

    pysnmp returns texts with other than printable ASCII characters as "0x...".
    """
    if text and re.fullmatch(r"0x(?:[0-9a-f]{2})+", text):
        data = bytes.fromhex(text[2:])
        try:
            text = data.decode()
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    return text.strip("\0 ") or None if text else None


def get_model(info: dict[str, Any]) -> str | None:
    """Return the model name, or the location if the printer reports no model."""
    pid = re.search(r"PID:([^,;]*)", info.get("description") or "")
    return (
        _clean(pid[1] if pid else None)
        or _clean(info.get("model"))
        or _clean(info.get("location"))
    )


def get_serial_number(info: dict[str, Any]) -> str | None:
    """Return the serial number for display.

    Unique IDs must not use it, see get_printer_id.
    """
    return info.get("serial_number") or _clean(info.get("oki_serial_number"))


def get_manufacturer(info: dict[str, Any]) -> str:
    """Return the manufacturer name."""
    description = info.get("description") or ""
    if "HP" in description or "Hewlett-Packard" in description:
        return "HP"
    for manufacturer in _MANUFACTURERS:
        if manufacturer in description:
            return manufacturer
    return "Unknown"


def is_oki(info: dict[str, Any]) -> bool:
    """Return True for OKI printers, which have additional values."""
    return (info.get("description") or "").startswith(OKI_DESCRIPTION_PREFIX)


def get_firmware(info: dict[str, Any]) -> str | None:
    """Return the firmware version of OKI printers.

    Their description names the network card first, then the printer:
    "OKI <card> Rev.<version> ...: Attached to <model> Rev.<version> : ..."
    """
    if not is_oki(info):
        return None
    firmware = re.search(r"Attached to .+? Rev\.([\w.]+)", info["description"])
    return firmware[1] if firmware else None
