"""Check the values and attributes of paper trays."""

import unittest
from unittest.mock import MagicMock, patch

from custom_components.snmp_printer.const import (
    OID_INPUT_CURRENT_LEVEL,
    OID_INPUT_DESCRIPTION,
    OID_INPUT_MAX_CAPACITY,
    OID_INPUT_MEDIA_NAME,
    OID_INPUT_STATUS,
)
from custom_components.snmp_printer.sensor import PrinterTraySensor
from custom_components.snmp_printer.snmp_client import SNMPClient

HOST = "192.0.2.10"


class TrayTest(unittest.IsolatedAsyncioTestCase):
    """Read trays and show them as sensors."""

    async def _get_sensor(self, level="50", status="0", media="PLAIN"):
        values = {
            OID_INPUT_DESCRIPTION: {"1": "Tray 1"},
            OID_INPUT_MAX_CAPACITY: {"1": "200"},
            OID_INPUT_CURRENT_LEVEL: {"1": level},
            OID_INPUT_STATUS: {} if status is None else {"1": status},
            OID_INPUT_MEDIA_NAME: {"1": media},
        }

        async def walk(oid):
            return values[oid]

        client = SNMPClient(HOST)
        with patch.object(client, "_walk_oid", walk):
            trays = await client.get_input_trays()
        coordinator = MagicMock(data={"info": {}, "input_trays": trays})
        entry = MagicMock(unique_id="S1", data={"host": HOST})
        return PrinterTraySensor(coordinator, entry, trays[0])

    async def test_attributes(self):
        sensor = await self._get_sensor()
        self.assertEqual(sensor.native_value, 25)
        attributes = sensor.extra_state_attributes
        self.assertEqual(attributes["status"], "idle")
        self.assertEqual(attributes["media_name"], "PLAIN")
        self.assertEqual(attributes["max_capacity"], 200)
        self.assertEqual(attributes["current_level"], 50)

    async def test_unknown_level(self):
        for level in ("-2", "-3"):
            with self.subTest(level=level):
                sensor = await self._get_sensor(level=level, media="")
                self.assertIsNone(sensor.native_value)
                attributes = sensor.extra_state_attributes
                self.assertIsNone(attributes["current_level"])
                self.assertIsNone(attributes["media_name"])

    async def test_status(self):
        for value, expected in (
            ("4", "active"),
            ("3", "broken"),
            ("7", "unknown"),
            ("9", "warning"),
            ("11", "broken"),
            ("40", "offline"),
            ("25", "critical"),
            ("32", "offline"),
            ("64", "idle"),
            ("text", None),
            (None, None),
        ):
            with self.subTest(value=value):
                sensor = await self._get_sensor(status=value)
                status = sensor.extra_state_attributes["status"]
                self.assertEqual(status, expected)


if __name__ == "__main__":
    unittest.main()
