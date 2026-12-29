"""Check which discovered devices are probed, and how often."""

import unittest
from ipaddress import ip_address
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.snmp_printer import config_flow
from custom_components.snmp_printer.const import DISCOVERY_RETRY_INTERVAL

IPV4 = "192.0.2.10"
IPV6 = "2001:db8::10"


def _announce(*addresses):
    return SimpleNamespace(ip_addresses=[ip_address(item) for item in addresses])


class DiscoveryTest(unittest.IsolatedAsyncioTestCase):
    """Check announced devices."""

    def setUp(self):
        for hosts in (
            config_flow.SNMPPrinterConfigFlow._discovered_hosts,
            config_flow.SNMPPrinterConfigFlow._failed_hosts,
        ):
            hosts.clear()
            self.addCleanup(hosts.clear)

    def test_host(self):
        for addresses, expected in (
            ((IPV4,), IPV4),
            ((IPV6, IPV4), IPV4),
            (("169.254.0.1", IPV4), IPV4),
            (("127.0.0.1",), None),
            ((IPV6,), None),
        ):
            with self.subTest(addresses=addresses):
                host = config_flow._get_printer_host(_announce(*addresses))
                self.assertEqual(host, expected)

    async def test_silent_device_is_retried_later(self):
        client = MagicMock(
            return_value=MagicMock(get_system_info=AsyncMock(side_effect=OSError))
        )
        for now, probes in (
            (1000, 2),  # SNMP v2c and v1
            (1000 + DISCOVERY_RETRY_INTERVAL - 1, 0),
            (1000 + DISCOVERY_RETRY_INTERVAL, 2),
        ):
            flow = config_flow.SNMPPrinterConfigFlow()
            flow._async_current_entries = lambda include_ignore=None: []
            client.reset_mock()
            with (
                self.subTest(now=now),
                patch.object(config_flow, "SNMPClient", client),
                patch.object(config_flow.time, "monotonic", return_value=now),
                self.assertNoLogs(config_flow._LOGGER, "WARNING"),
            ):
                result = await flow.async_step_zeroconf(_announce(IPV4))
                self.assertEqual(result["reason"], "not_printer")
                self.assertEqual(client.call_count, probes)


if __name__ == "__main__":
    unittest.main()
