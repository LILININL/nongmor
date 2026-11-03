import tempfile
import time
import unittest
from concurrent.futures import Future
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from demo_session import DemoSession, Journal


class Planner:
    def __init__(self):
        self.calls = 0

    def propose(self, *args):
        self.calls += 1
        return {"ok": True, "plan": {"action": "wait", "reason": "wait"}, "decision_hash": "abc1234567", "planner_version": "test"}

    def close(self):
        pass


class Feed:
    def __init__(self, mt5):
        self._mt5 = mt5
        self.symbol = "XAUUSD.test"


class SessionMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2
    TIMEFRAME_M1 = 1

    def __init__(self, trade_mode=0):
        self.account = SimpleNamespace(server="Demo-Server", login=123456, trade_mode=trade_mode,
                                       trade_allowed=True, trade_expert=True, margin_free=1000)
        self.orders_sent = 0
        self.trade_allowed = True

    def account_info(self):
        return self.account

    def terminal_info(self):
        return SimpleNamespace(connected=True, trade_allowed=self.trade_allowed, tradeapi_disabled=False)

    def symbol_info(self, symbol):
        return None

    def positions_get(self, **kwargs):
        return None

    def copy_rates_from_pos(self, *args):
        return None

    def history_deals_get(self, *args):
        return ()

    def order_send(self, *args):
        self.orders_sent += 1
        raise AssertionError("tests must never send orders")


class BrokerSpy:
    MAGIC = 26110301

    def __init__(self):
        self.executed = []

    def _demo_account(self, **kwargs):
        return SimpleNamespace(trade_allowed=True, trade_expert=True)

    def execute(self, plan):
        self.executed.append(plan)
        return {"status": "done"}


class JournalTests(unittest.TestCase):
    def test_unsettled_intent_survives_restart_until_confirmed_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            journal = Journal(path)
            journal.log("demo_order_intent", {"decision_id": "d1", "symbol": "XAUUSD"})
            reopened = Journal(path)
            self.assertIn("d1", reopened.pending)
            reopened.log("demo_order_result", {"decision_id": "d1", "status": "done"})
            after_confirm = Journal(path)
            self.assertNotIn("d1", after_confirm.pending)

    def test_duplicate_deal_does_not_double_count_commission_and_fees(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            row = {"ticket": 10, "position_id": 20, "profit": 5, "commission": -1,
                   "swap": 0.5, "fee": 0.25}
            journal = Journal(path)
            journal.log("demo_deal", row)
            journal.log("demo_deal", row)
            reopened = Journal(path)
            self.assertEqual(reopened.net_pnl, 4.75)
            self.assertEqual(reopened.seen_deals, {10})
            self.assertEqual(reopened.position_ids, {20})

    def test_market_context_is_excluded_from_recent_history(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / "events.jsonl")
            journal.log("ai_decision", {"decision_id": "d0"})
            journal.log("market_context", {"context_id": "c0", "context": {"execution_history": []}})
            reopened = Journal(journal.path)
            self.assertEqual([row["event"] for row in reopened.recent], ["ai_decision"])


class DemoSessionTests(unittest.TestCase):
    def test_session_refuses_real_account_before_binding_or_planner(self):
        with tempfile.TemporaryDirectory() as directory:
            mt5 = SessionMT5(trade_mode=SessionMT5.ACCOUNT_TRADE_MODE_REAL)
            planner = Planner()
            with self.assertRaisesRegex(RuntimeError, "Demo"):
                DemoSession(Feed(mt5), directory, planner=planner)
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertEqual(planner.calls, 0)

    def test_expired_reply_is_recorded_but_never_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            mt5, planner = SessionMT5(), Planner()
            session = DemoSession(Feed(mt5), directory, planner=planner)
            session.broker = BrokerSpy()
            session.history_at = time.monotonic()
            session.last_receipt = time.monotonic()
            session.role = "trend"
            session.context_id = "context-1"
            session.review_started = time.monotonic() - 66
            session.future = SimpleNamespace(
                done=lambda: True,
                result=lambda: {"ok": True, "plan": {"action": "open", "side": "buy", "volume": 1},
                                "decision_hash": "abcdef123456", "planner_version": "test"},
            )
            session.tick({"broker_timestamp_ms": 1000}, {"timestamp_ms": 1000})
            self.assertEqual(session.broker.executed, [])
            self.assertTrue(any("expired" in row["event"] for row in session.journal.recent))
            session.close()

    @patch("demo_session.enable_at_startup", return_value={"status": "ready", "reason": "test"})
    def test_phase_and_reply_metadata_reflect_real_future_state(self, unused_startup):
        with tempfile.TemporaryDirectory() as directory:
            mt5, planner = SessionMT5(), Planner()
            session = DemoSession(Feed(mt5), directory, planner=planner)
            session.history_at = time.monotonic()
            session.last_receipt = time.monotonic()
            session.next_review = time.monotonic() + 60

            idle = session.tick({"broker_timestamp_ms": 1000}, None)
            self.assertEqual(idle["phase"], "waiting")
            self.assertIsNone(idle["active_role"])

            future = Future()
            future.set_running_or_notify_cancel()
            session.future, session.role = future, "trend"
            busy = session.tick({"broker_timestamp_ms": 1000}, None)
            self.assertEqual(busy["phase"], "analyzing")
            self.assertEqual(busy["active_role"], "trend")

            session.context_id = "context-1"
            session.review_started = time.monotonic()
            future.set_result({"ok": True, "plan": {"action": "wait", "reason": "long strategy prose"},
                               "decision_hash": "abcdef123456", "planner_version": "test"})
            answered = session.tick({"broker_timestamp_ms": 1000}, None)
            self.assertEqual(answered["phase"], "waiting")
            self.assertEqual(answered["response_count"], 1)
            self.assertIsInstance(answered["last_reply_ms"], int)
            self.assertIsNone(answered["active_role"])
            self.assertNotIn("long strategy prose", answered["status"])
            session.close()

    def test_invalid_market_sdk_data_stops_before_planner_and_orders(self):
        with tempfile.TemporaryDirectory() as directory:
            mt5, planner = SessionMT5(), Planner()
            session = DemoSession(Feed(mt5), directory, planner=planner)
            session.history_at = time.monotonic()
            with self.assertRaisesRegex(RuntimeError, "ข้อมูลบริบทตลาดไม่ครบ"):
                session.tick({"broker_timestamp_ms": 1000, "account": {}}, {"timestamp_ms": 1000})
            self.assertEqual(planner.calls, 0)
            self.assertEqual(session.future, None)
            self.assertEqual(mt5.orders_sent, 0)
            session.close()

    @patch("demo_session.enable_at_startup", return_value={"status": "failed", "reason": "test: no UI"})
    def test_trading_off_still_keeps_quotes_without_starting_planner(self, unused_startup):
        with tempfile.TemporaryDirectory() as directory:
            mt5, planner = SessionMT5(), Planner()
            mt5.trade_allowed = False
            session = DemoSession(Feed(mt5), directory, planner=planner)
            session.history_at = time.monotonic()
            result = session.tick({"broker_timestamp_ms": 1000}, {"timestamp_ms": 1000, "bid": 1, "ask": 2})
            self.assertEqual(len(session.quotes), 1)
            self.assertIn("Algo Trading ปิดอยู่", result["status"])
            self.assertEqual(result["phase"], "paused")
            self.assertEqual(planner.calls, 0)
            self.assertIsNone(session.future)
            self.assertEqual(mt5.orders_sent, 0)
            session.close()


if __name__ == "__main__":
    unittest.main()
