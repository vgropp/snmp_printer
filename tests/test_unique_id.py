"""Check the IDs of printers, with the real Home Assistant registries (issue #34)."""

import inspect
import tempfile
import unittest
from types import MappingProxyType

from homeassistant import loader
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.snmp_printer.const import DOMAIN
from custom_components.snmp_printer.unique_id import async_update_ids, get_printer_id

HOST = "192.0.2.10"
MAC = "00:00:5e:00:53:01"


class PrinterIdTest(unittest.TestCase):
    """Check the order of the possible IDs."""

    def test_order(self):
        for serial, entry_id, mac, expected in (
            ("S1", "E1", MAC, "S1"),
            (None, "E1", MAC, "E1"),
            (None, None, MAC, MAC),
            (None, None, None, HOST),
        ):
            with self.subTest(expected=expected):
                info = {"serial_number": serial, "mac_address": mac}
                self.assertEqual(get_printer_id(info, HOST, entry_id), expected)


class UpdateIdsTest(unittest.IsolatedAsyncioTestCase):
    """Convert the IDs of older versions."""

    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.hass = HomeAssistant(directory.name)
        self.addAsyncCleanup(self.hass.async_stop, force=True)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        loader.async_setup(self.hass)
        await async_load_base_functionality(self.hass)
        self.devices = dr.async_get(self.hass)
        self.entities = er.async_get(self.hass)

    def entry(self, unique_id=None):
        values = {
            "version": 1,
            "minor_version": 1,
            "domain": DOMAIN,
            "title": "printer",
            "data": {"host": HOST},
            "options": {},
            "source": "user",
            "unique_id": unique_id,
            "discovery_keys": MappingProxyType({}),
            "subentries_data": (),
        }
        known = inspect.signature(ConfigEntry).parameters
        entry = ConfigEntry(**{k: v for k, v in values.items() if k in known})
        self.hass.config_entries._entries[entry.entry_id] = entry
        return entry

    def add(self, entry, printer_id, key="status"):
        """Register a device and a sensor like the integration does."""
        device = self.devices.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, printer_id)}
        )
        return self.entities.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{printer_id}_{key}",
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=f"printer_{key}",
        )

    def update(self, entry, serial=None, mac=MAC):
        info = {"serial_number": serial, "mac_address": mac}
        async_update_ids(self.hass, entry, info)

    async def test_none_is_replaced(self):
        entry = self.entry()
        before = [self.add(entry, None, key) for key in ("status", "supply_1.1")]
        self.entities.async_update_entity(before[0].entity_id, name="My printer")
        for _ in range(2):  # The second start must not change anything
            self.update(entry)
            self.assertEqual(entry.unique_id, MAC)
            for old, key in zip(before, ("status", "supply_1.1"), strict=True):
                new = self.entities.async_get(old.entity_id)
                self.assertEqual(new.unique_id, f"{MAC}_{key}")
                self.assertEqual((new.id, new.device_id), (old.id, old.device_id))
            self.assertEqual(
                self.entities.async_get(before[0].entity_id).name, "My printer"
            )
            device = self.devices.async_get(before[0].device_id)
            self.assertEqual(device.identifiers, {(DOMAIN, MAC)})
        # The sensors of the new version find the old entities
        self.assertEqual(self.add(entry, MAC).entity_id, before[0].entity_id)

    async def test_printer_with_serial_is_unchanged(self):
        entry = self.entry("S1")
        old = self.add(entry, "S1")
        self.update(entry, "S1")
        self.assertEqual(entry.unique_id, "S1")
        self.assertEqual(self.entities.async_get(old.entity_id), old)

    async def test_serial_replaces_saved_mac(self):
        for substitute in (MAC, HOST):
            with self.subTest(substitute=substitute):
                serial = f"S-{substitute}"
                entry = self.entry(substitute)
                old = self.add(entry, substitute)
                self.update(entry, serial)
                self.assertEqual(entry.unique_id, serial)
                new = self.entities.async_get(old.entity_id)
                self.assertEqual(new.unique_id, f"{serial}_status")
                device = self.devices.async_get(old.device_id)
                self.assertEqual(device.identifiers, {(DOMAIN, serial)})

    async def test_sensors_in_use_win_over_leftovers(self):
        """Older versions left host based sensors if the printer was off."""
        entry = self.entry()
        leftover, used = self.add(entry, HOST), self.add(entry, None)
        self.update(entry)
        self.assertEqual(
            self.entities.async_get(used.entity_id).unique_id, f"{MAC}_status"
        )
        self.assertEqual(
            self.entities.async_get(leftover.entity_id).unique_id, f"{HOST}_status"
        )

    async def test_existing_target_is_kept(self):
        entry = self.entry()
        old, new = self.add(entry, None), self.add(entry, MAC)
        self.update(entry)
        self.assertEqual(
            self.entities.async_get(old.entity_id).unique_id, old.unique_id
        )
        self.assertEqual(
            self.entities.async_get(new.entity_id).unique_id, new.unique_id
        )

    async def test_two_printers_without_serial(self):
        first, second = self.entry(), self.entry()
        old = self.add(first, None)
        self.devices.async_get_or_create(
            config_entry_id=second.entry_id, identifiers={(DOMAIN, None)}
        )
        other_mac = "00:00:5e:00:53:02"
        self.update(first)
        self.update(second, mac=other_mac)
        added = self.add(second, other_mac)
        self.assertNotEqual(added.entity_id, old.entity_id)
        self.assertNotEqual(added.device_id, old.device_id)
        self.assertEqual((first.unique_id, second.unique_id), (MAC, other_mac))

    async def test_id_of_another_entry_is_not_taken(self):
        self.entry(MAC)
        entry = self.entry()
        self.update(entry)
        self.assertIsNone(entry.unique_id)


if __name__ == "__main__":
    unittest.main()
