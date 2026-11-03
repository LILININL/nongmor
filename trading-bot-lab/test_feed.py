import unittest
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from feed import LiveFeed


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.mt5 = Mock()
        self.mt5.terminal_info.return_value = SimpleNamespace(connected=True, ping_last=185000)
        self.mt5.symbol_info.return_value = SimpleNamespace(trade_mode=4, digits=2, point=0.01)
        self.feed = LiveFeed(terminal_path="C:/mt5/terminal64.exe", mt5=self.mt5, process_paths=["C:/mt5/terminal64.exe"])

    def test_refuses_to_initialize_when_exact_terminal_is_not_running(self):
        feed = LiveFeed(mt5=self.mt5, process_paths=["C:/other/terminal64.exe"])
        with self.assertRaisesRegex(RuntimeError, "ไม่พบ MT5"):
            feed.connect()
        self.mt5.initialize.assert_not_called()

    def test_waits_for_update_then_preserves_server_clock_and_ping_units(self):
        self.feed.connect()
        with patch("feed.time.time", return_value=1000):
            self.mt5.symbol_info_tick.side_effect = [
                SimpleNamespace(time_msc=8_200_000, time=8200, bid=2000.1, ask=2000.2),
                SimpleNamespace(time_msc=8_201_000, time=8201, bid=2000.1, ask=2000.2),
                SimpleNamespace(time_msc=8_201_000, time=8201, bid=2000.1, ask=2000.2),
            ]
            self.assertIsNone(self.feed.next_quote())
            quote = self.feed.next_quote()
            self.assertEqual(quote["timestamp_ms"], 1_000_000)
            self.assertEqual(quote["broker_timestamp_ms"], 8_201_000)
            self.assertEqual(quote["ping_ms"], 185)
            self.assertGreaterEqual(quote["read_ms"], 0)
            self.assertIsNone(self.feed.next_quote())

    def test_unchanged_old_price_and_invalid_quotes_are_not_emitted(self):
        self.feed.connect()
        with patch("feed.time.time", return_value=1000):
            self.mt5.symbol_info_tick.side_effect = [
                SimpleNamespace(time_msc=100_000, time=100, bid=2000, ask=2001),
                SimpleNamespace(time_msc=100_000, time=100, bid=2000, ask=2001),
                SimpleNamespace(time_msc=1_000_001, time=1000, bid=float("nan"), ask=2001),
                SimpleNamespace(time_msc=1_000_002, time=1000, bid=2002, ask=2001),
            ]
            self.assertIsNone(self.feed.next_quote())
            self.assertIsNone(self.feed.next_quote())
            self.assertIsNone(self.feed.next_quote())
            self.assertIsNone(self.feed.next_quote())

    def test_clock_reversal_requests_reconnection_and_unknown_ping_stays_unknown(self):
        self.mt5.terminal_info.return_value = SimpleNamespace(connected=True, ping_last=0)
        self.feed.connect()
        self.mt5.symbol_info_tick.side_effect = [
            SimpleNamespace(time_msc=2_000_000, time=2000, bid=2000, ask=2001),
            SimpleNamespace(time_msc=2_001_000, time=2001, bid=2000, ask=2001),
            SimpleNamespace(time_msc=1_999_000, time=1999, bid=2000, ask=2001),
        ]
        self.assertIsNone(self.feed.next_quote())
        self.assertIsNone(self.feed.next_quote()["ping_ms"])
        with self.assertRaisesRegex(RuntimeError, "นาฬิกาฟีดถอยหลัง"):
            self.feed.next_quote()

    def test_connection_has_finite_timeout(self):
        self.feed.connect()
        self.mt5.initialize.assert_called_once_with(str(self.feed.terminal_path), timeout=5000)

    def test_no_trade_functions_are_called(self):
        self.feed.connect()
        self.assertFalse(any("order" in call[0] for call in self.mt5.method_calls))

    def test_trade_snapshot_maps_read_only_account_positions_orders_and_market(self):
        self.feed.connect()
        self.mt5.terminal_info.return_value = SimpleNamespace(connected=True, ping_last=185000)
        self.mt5.account_info.return_value = SimpleNamespace(
            login=12345678, name="Private Name", currency="USD", balance=1000.0, credit=0.0,
            equity=1020.0, profit=20.0, margin=10.0, margin_free=1010.0, margin_level=10200.0,
            leverage=100, trade_mode=0, server="Broker-Demo")
        self.mt5.positions_get.return_value = (SimpleNamespace(
            ticket=22, time_msc=3000, type=0, symbol="XAUUSD", volume=0.1, price_open=2000.0,
            sl=0.0, tp=0.0, price_current=2002.0, swap=-0.1, profit=20.0, comment=""),)
        self.mt5.orders_get.return_value = (SimpleNamespace(
            ticket=33, time_setup_msc=4000, type=2, symbol="XAUUSD", volume_initial=0.1,
            volume_current=0.1, price_open=1990.0, sl=0.0, tp=0.0, price_current=2001.0,
            price_stoplimit=0.0, comment=""),)
        self.mt5.symbol_info_tick.return_value = SimpleNamespace(time_msc=5000, time=5, bid=2001.0, ask=2001.2, last=0)
        with patch("feed.time.time", return_value=10):
            snapshot = self.feed.trade_snapshot()
        self.assertEqual(snapshot["ping_ms"], 185)
        self.assertAlmostEqual(snapshot["spread_points"], 20)
        self.assertEqual(snapshot["account"]["login_masked"], "••••5678")
        self.assertNotIn("name", snapshot["account"])
        self.assertEqual(len(snapshot["positions"]), 1)
        self.assertEqual(len(snapshot["orders"]), 1)
        self.assertEqual(snapshot["last"], 0)
        json.dumps(snapshot)
        self.assertFalse(any("order_send" in call[0] or "order_check" in call[0] for call in self.mt5.method_calls))

    def test_trade_snapshot_distinguishes_empty_lists_from_failed_reads(self):
        self.feed.connect()
        self.mt5.account_info.return_value = SimpleNamespace(
            login=1234, currency="USD", balance=0.0, credit=0.0, equity=0.0, profit=0.0,
            margin=0.0, margin_free=0.0, margin_level=0.0, leverage=1, trade_mode=0, server="S")
        self.mt5.positions_get.return_value = ()
        self.mt5.orders_get.return_value = ()
        self.mt5.symbol_info_tick.return_value = SimpleNamespace(time_msc=5000, time=5, bid=2001, ask=2001.2, last=0)
        with patch("feed.time.time", return_value=10):
            snapshot = self.feed.trade_snapshot()
        self.assertEqual(snapshot["positions"], [])
        self.assertEqual(snapshot["orders"], [])

        for method in ("account_info", "positions_get", "orders_get"):
            with self.subTest(method=method):
                getattr(self.mt5, method).return_value = None
                with self.assertRaises(RuntimeError):
                    self.feed.trade_snapshot()


if __name__ == "__main__":
    unittest.main()
