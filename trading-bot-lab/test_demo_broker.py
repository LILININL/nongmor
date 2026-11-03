import unittest
from types import SimpleNamespace

from demo_broker import DemoBroker


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2
    SYMBOL_TRADE_MODE_DISABLED = 0
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_ACTION_SLTP = 6
    ORDER_TIME_GTC = 0
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010

    def __init__(self):
        self.accounts = []
        self.positions = ()
        self.filling_mode = 3
        self.terminal_trade_allowed = True
        self.check_result = SimpleNamespace(retcode=0)
        self.send_result = SimpleNamespace(retcode=10009, order=71, deal=81, volume=0.03)
        self.calls = []
        self.request = None

    def terminal_info(self):
        self.calls.append("terminal_info")
        return SimpleNamespace(connected=True, trade_allowed=self.terminal_trade_allowed, tradeapi_disabled=False)

    def account_info(self):
        self.calls.append("account_info")
        return self.accounts.pop(0) if self.accounts else SimpleNamespace(
            login=1234, server="Demo", trade_mode=0, margin_mode=2,
            trade_allowed=True, trade_expert=True, margin_free=1000)

    def symbol_info(self, symbol):
        self.calls.append(("symbol_info", symbol))
        return SimpleNamespace(trade_mode=4, point=0.01, trade_tick_size=0.1, volume_min=0.01,
                               volume_step=0.01, volume_max=10, trade_stops_level=2, filling_mode=self.filling_mode)

    def symbol_info_tick(self, symbol):
        self.calls.append(("symbol_info_tick", symbol))
        return SimpleNamespace(bid=2000.0, ask=2000.2)

    def positions_get(self, **kwargs):
        self.calls.append(("positions_get", kwargs))
        return self.positions

    def order_check(self, request):
        self.calls.append("order_check")
        self.request = dict(request)
        return self.check_result

    def order_send(self, request):
        self.calls.append("order_send")
        return self.send_result


class DemoBrokerTests(unittest.TestCase):
    def test_filling_flags_work_with_installed_python_sdk_exports(self):
        import MetaTrader5 as sdk
        broker = DemoBroker(sdk, 1234, lambda *args: None)
        self.assertEqual(broker._filling(SimpleNamespace(filling_mode=1)), sdk.ORDER_FILLING_FOK)
        self.assertEqual(broker._filling(SimpleNamespace(filling_mode=2)), sdk.ORDER_FILLING_IOC)
        self.assertEqual(broker._filling(SimpleNamespace(filling_mode=3)), sdk.ORDER_FILLING_FOK)
        with self.assertRaisesRegex(RuntimeError, "FOK"):
            broker._filling(SimpleNamespace(filling_mode=0))

    def setUp(self):
        self.mt5 = FakeMT5()
        self.events = []
        self.broker = DemoBroker(self.mt5, 1234, lambda name, data: self.events.append((name, data)), symbol="XAUUSD.a", expected_server="Demo")

    def plan(self, **kwargs):
        return {"action": "open", "symbol": "XAUUSD.a", "strategy": "trend-v1", "decision_id": "d-1",
                "side": "buy", "volume": 0.03, **kwargs}

    def test_real_account_is_rejected_before_trade_apis(self):
        self.mt5.accounts = [SimpleNamespace(login=1234, trade_mode=1)]
        with self.assertRaisesRegex(RuntimeError, "Demo"):
            self.broker.execute(self.plan())
        self.assertFalse(any(isinstance(c, tuple) and c[0] == "positions_get" for c in self.mt5.calls))
        self.assertNotIn("order_check", self.mt5.calls)
        self.assertNotIn("order_send", self.mt5.calls)

    def test_readonly_identity_check_allows_trading_off_but_execution_does_not(self):
        self.mt5.terminal_trade_allowed = False
        account = self.broker._demo_account(require_permissions=False)
        self.assertEqual(account.login, 1234)
        with self.assertRaisesRegex(RuntimeError, "ไม่พร้อม"):
            self.broker.execute(self.plan())
        self.assertNotIn("order_check", self.mt5.calls)
        self.assertNotIn("order_send", self.mt5.calls)

    def test_account_switch_is_rechecked_immediately_before_send(self):
        demo = SimpleNamespace(login=1234, server="Demo", trade_mode=0, margin_mode=2, trade_allowed=True, trade_expert=True, margin_free=1000)
        other_server = SimpleNamespace(login=1234, server="Other", trade_mode=0, margin_mode=2, trade_allowed=True, trade_expert=True, margin_free=1000)
        self.mt5.accounts = [demo, demo, other_server]
        with self.assertRaisesRegex(RuntimeError, "server"):
            self.broker.execute(self.plan())
        self.assertIn("order_check", self.mt5.calls)
        self.assertNotIn("order_send", self.mt5.calls)
        self.assertEqual(self.events, [])

    def test_feed_resolved_symbol_is_used_and_volume_is_plan_controlled(self):
        result = self.broker.execute(self.plan(sl=1998.76, tp=None))
        self.assertEqual(result["status"], "done")
        request = self.mt5.request
        self.assertEqual(request["symbol"], "XAUUSD.a")
        self.assertEqual(request["volume"], 0.03)
        self.assertEqual(request["sl"], 1998.8)
        self.assertEqual(request["tp"], 0.0)
        self.assertEqual(request["action"], self.mt5.TRADE_ACTION_DEAL)
        self.assertTrue(request["comment"].startswith("LAB-"))
        self.assertLessEqual(len(request["comment"]), 31)
        self.assertEqual([e[0] for e in self.events], ["demo_order_intent", "demo_order_result"])
        self.assertEqual(self.events[1][1]["fill_volume"], 0.03)

    def test_invalid_volume_and_unapproved_symbol_do_not_send(self):
        for plan in (self.plan(volume=0.025), self.plan(symbol="OTHER")):
            with self.subTest(plan=plan):
                with self.assertRaises(ValueError):
                    self.broker.execute(plan)
        self.assertNotIn("order_send", self.mt5.calls)

    def test_foreign_position_cannot_be_closed_or_modified(self):
        self.mt5.positions = (SimpleNamespace(ticket=44, magic=7, volume=0.03, type=0, sl=0, tp=0),)
        for action in ("close", "modify"):
            result = self.broker.execute({"action": action, "ticket": 44, "symbol": "XAUUSD.a", "sl": 2001.0})
            self.assertEqual(result["status"], "skipped")
        self.assertNotIn("order_check", self.mt5.calls)
        self.assertNotIn("order_send", self.mt5.calls)

    def test_only_owned_positions_can_close_or_modify(self):
        self.mt5.positions = (SimpleNamespace(ticket=44, magic=DemoBroker.MAGIC, volume=0.05,
                                               type=0, sl=1990.0, tp=2010.0),)
        close = self.broker.execute({"action": "close", "ticket": 44, "volume": 0.02, "symbol": "XAUUSD.a"})
        self.assertEqual(close["status"], "done")
        self.assertEqual(self.mt5.request["type"], self.mt5.ORDER_TYPE_SELL)
        self.assertEqual(self.mt5.request["position"], 44)
        self.assertEqual(self.mt5.request["volume"], 0.02)

        modify = self.broker.execute({"action": "modify", "ticket": 44, "symbol": "XAUUSD.a", "sl": 1995.04})
        self.assertEqual(modify["status"], "done")
        self.assertEqual(self.mt5.request["action"], self.mt5.TRADE_ACTION_SLTP)
        self.assertEqual(self.mt5.request["sl"], 1995.0)
        self.assertEqual(self.mt5.request["tp"], 2010.0)

    def test_null_close_volume_defaults_full_and_null_modify_levels_are_preserved(self):
        self.mt5.positions = (SimpleNamespace(ticket=44, magic=DemoBroker.MAGIC, volume=0.05,
                                               type=0, sl=1990.0, tp=2010.0),)
        closed = self.broker.execute({"action": "close", "ticket": 44, "volume": None, "symbol": "XAUUSD.a"})
        self.assertEqual(closed["status"], "done")
        self.assertEqual(self.mt5.request["volume"], 0.05)

        modified = self.broker.execute({"action": "modify", "ticket": 44, "sl": None, "tp": 2020.0})
        self.assertEqual(modified["status"], "done")
        self.assertEqual(self.mt5.request["sl"], 1990.0)
        self.assertEqual(self.mt5.request["tp"], 2020.0)

    def test_modify_with_both_levels_none_is_rejected(self):
        self.mt5.positions = (SimpleNamespace(ticket=44, magic=DemoBroker.MAGIC, volume=0.05,
                                               type=0, sl=1990.0, tp=2010.0),)
        with self.assertRaises(ValueError):
            self.broker.execute({"action": "modify", "ticket": 44, "sl": None, "tp": None})
        self.assertNotIn("order_check", self.mt5.calls)

    def test_known_final_server_rejections_do_not_latch_ambiguous_state(self):
        for code in (10020, 10021, 10022, 10024, 10025, 10026, 10027):
            with self.subTest(code=code):
                self.mt5.send_result = SimpleNamespace(retcode=code, order=0, deal=0, volume=0)
                self.assertEqual(self.broker.execute(self.plan())["status"], "rejected")
        self.mt5.send_result = SimpleNamespace(retcode=10009, order=72, deal=82, volume=0.03)
        self.assertEqual(self.broker.execute(self.plan())["status"], "done")

    def test_success_does_not_block_following_strategy_entry(self):
        self.assertEqual(self.broker.execute(self.plan())["status"], "done")
        self.assertEqual(self.broker.execute(self.plan(decision_id="d-2"))["status"], "done")
        self.assertEqual(self.mt5.calls.count("order_send"), 2)

    def test_netting_account_will_not_open_against_foreign_position(self):
        self.mt5.positions = (SimpleNamespace(ticket=9, magic=73),)
        self.mt5.account_info = lambda: SimpleNamespace(login=1234, server="Demo", trade_mode=0,
            margin_mode=0, trade_allowed=True, trade_expert=True, margin_free=1000)
        result = self.broker.execute(self.plan())
        self.assertEqual(result["status"], "skipped")
        self.assertNotIn("order_check", self.mt5.calls)
        self.assertNotIn("order_send", self.mt5.calls)

    def test_invalid_boolean_or_nonfinite_volume_is_rejected(self):
        for value in (True, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.broker.execute(self.plan(volume=value))
        self.assertNotIn("order_send", self.mt5.calls)

    def test_uncertain_send_blocks_until_operator_reconciliation(self):
        self.mt5.send_result = None
        self.assertEqual(self.broker.execute(self.plan())["status"], "unknown")
        send_count = self.mt5.calls.count("order_send")
        self.assertEqual(self.broker.execute(self.plan())["status"], "blocked")
        self.assertEqual(self.mt5.calls.count("order_send"), send_count)
        with self.assertRaises(RuntimeError):
            self.broker.reconcile()
        self.broker.reconcile(operator_confirmed=True)
        self.mt5.send_result = SimpleNamespace(retcode=10009, order=72, deal=82, volume=0.03)
        self.assertEqual(self.broker.execute(self.plan())["status"], "done")

    def test_failed_preflight_never_sends(self):
        self.mt5.check_result = SimpleNamespace(retcode=10016)
        self.assertEqual(self.broker.execute(self.plan())["status"], "rejected")
        self.assertNotIn("order_send", self.mt5.calls)

    def test_unknown_actions_are_not_arbitrary_sdk_requests(self):
        with self.assertRaises(ValueError):
            self.broker.execute({"action": "run", "code": "anything"})
        self.assertNotIn("order_send", self.mt5.calls)


if __name__ == "__main__":
    unittest.main()
