"""Check model, manufacturer and the values of OKI printers."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.snmp_printer.const import OID_OKI_SERIAL_NUMBER
from custom_components.snmp_printer.device import (
    get_firmware,
    get_manufacturer,
    get_model,
)
from custom_components.snmp_printer.sensor import PrinterStatusSensor
from custom_components.snmp_printer.snmp_client import SNMPClient

HOST = "192.0.2.10"
MAC = "00:00:5e:00:53:01"
OKI = (
    "OKI OkiLAN 1234 Rev.01.02 10/100BASE Ethernet PrintServer: "
    "Attached to C100 Rev.03.04 : Copyright"
)


class DeviceTest(unittest.TestCase):
    """Check the values derived from the system information."""

    def test_model(self):
        for info, expected in (
            (
                {"description": "HP; PID:LaserJet 1,SN:2", "model": "Other"},
                "LaserJet 1",
            ),
            ({"description": "PID:;", "model": "C100"}, "C100"),
            ({"model": "0x4331303000", "location": "Office"}, "C100"),
            ({"model": "0x00", "location": "0x42fc726f"}, "Büro"),
            ({"model": None, "location": "0x42c3bc726f"}, "Büro"),
            ({"model": " ", "location": "Office"}, "Office"),
            ({"description": None, "model": None, "name": "printer"}, None),
        ):
            with self.subTest(info=info):
                self.assertEqual(get_model(info), expected)

    def test_manufacturer(self):
        for description, expected in (
            (OKI, "OKI"),
            ("Hewlett-Packard", "HP"),
            ("KYOCERA", "Unknown"),
            (None, "Unknown"),
        ):
            with self.subTest(description=description):
                self.assertEqual(
                    get_manufacturer({"description": description}), expected
                )

    def test_firmware(self):
        for description, expected in (
            (OKI, "03.04"),
            ("OKI printer", None),
            (OKI.removeprefix("OKI "), None),
            (None, None),
        ):
            with self.subTest(description=description):
                self.assertEqual(get_firmware({"description": description}), expected)

    def test_oki_serial_number_is_only_shown(self):
        info = {
            "description": OKI,
            "model": "C100",
            "serial_number": None,
            "oki_serial_number": "AB123",
            "mac_address": MAC,
        }
        entry = MagicMock(unique_id=None, data={"host": HOST})
        coordinator = MagicMock(data={"info": info, "device_name": None})
        sensor = PrinterStatusSensor(coordinator, entry)
        device = sensor.device_info
        if not isinstance(device, dict):  # Newer Home Assistant versions
            device = device.as_dict()
        self.assertEqual(device["serial_number"], "AB123")
        self.assertEqual(device["name"], "C100")
        self.assertEqual(device["sw_version"], "03.04")
        self.assertEqual(sensor.unique_id, f"{MAC}_status")
        self.assertEqual(sensor.extra_state_attributes["serial_number"], "AB123")


class RequestTest(unittest.IsolatedAsyncioTestCase):
    """Check which printers are asked for vendor values."""

    async def test_only_oki_is_asked(self):
        for description, asked in ((OKI, True), ("Canon", False), (None, False)):
            client = SNMPClient(HOST)
            client._mark_connection_success()
            get_oid = AsyncMock(return_value=description)
            with (
                self.subTest(description=description),
                patch.object(client, "_get_oid", get_oid),
            ):
                info = await client.get_system_info()
                self.assertEqual("oki_serial_number" in info, asked)
                requested = [call.args[0] for call in get_oid.await_args_list]
                self.assertEqual(OID_OKI_SERIAL_NUMBER in requested, asked)


if __name__ == "__main__":
    unittest.main()
