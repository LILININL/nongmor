import csv
import io
import unittest
from unittest.mock import Mock, patch

from app import run


class AppTests(unittest.TestCase):
    def feed(self):
        feed = Mock()
        feed.last_status = "ฟีดทำงาน"
        feed.trade_snapshot.return_value = {"connected": True, "symbol": "XAUUSD",
                                           "bid": 2000.1, "ask": 2000.2,
                                           "account": {"currency": "USD", "balance": 0, "equity": 0},
                                           "positions": [], "orders": []}
        return feed

    def test_records_quote_and_closes_feed_when_interrupted(self):
        feed = self.feed()
        feed.next_quote.return_value = {
            "timestamp_ms": 1_000_000, "symbol": "XAUUSD", "bid": 2000.1,
            "ask": 2000.2, "source": "ข้อมูลทดสอบตัวโปรแกรม",
            "broker_timestamp_ms": 8_200_000, "monotonic_ms": 1000,
            "ping_ms": 100, "read_ms": 1,
        }
        record, messages = io.StringIO(), []
        run(feed, record, display=messages.append, pause=Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(record.getvalue())))), 1)
        self.assertIn("กำลังเชื่อม MT5", messages[0])
        self.assertIn("MT5 เชื่อมต่อ", messages[1])
        rows = list(csv.DictReader(io.StringIO(record.getvalue())))
        self.assertEqual(rows[0]["broker_timestamp_ms"], "8200000")
        self.assertEqual(rows[0]["ping_ms"], "100")
        self.assertNotIn("balance", rows[0])
        self.assertEqual(messages[-1], "หยุดสนามทดลองแล้ว")
        feed.close.assert_called_once()

    def test_missing_quotes_do_not_trigger_simulated_trades(self):
        feed = self.feed()
        feed.next_quote.return_value = None
        with patch("app.Engine") as engine:
            run(feed, io.StringIO(), display=Mock(), pause=Mock(side_effect=KeyboardInterrupt))
        engine.return_value.on_quote.assert_not_called()
        feed.close.assert_called_once()

    def test_connection_retry_shows_progress_and_error(self):
        feed, messages = Mock(), []
        feed.connect.side_effect = RuntimeError("รอเปิด MT5")
        pauses = Mock(side_effect=[None, KeyboardInterrupt])
        run(feed, io.StringIO(), display=messages.append, pause=pauses)
        self.assertIn("ครั้งที่ 1", messages[0])
        self.assertIn("รอเปิด MT5", messages[1])
        self.assertIn("ครั้งที่ 2", messages[2])
        self.assertEqual(feed.close.call_count, 2)

    def test_demo_controller_receives_live_quote_and_closes_on_stop(self):
        feed = self.feed()
        feed.next_quote.return_value = None
        controller = Mock()
        controller.tick.return_value = {"mode": "demo", "status": "รอ AI"}
        with patch("app.Engine") as engine:
            run(feed, io.StringIO(), display=Mock(), pause=Mock(side_effect=KeyboardInterrupt),
                controller_factory=Mock(return_value=controller))
        engine.assert_not_called()
        controller.tick.assert_called_once()
        controller.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
