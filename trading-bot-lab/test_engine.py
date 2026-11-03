import unittest

from engine import Engine


def quote(ts, price, spread=0.2):
    return {"timestamp_ms": ts, "monotonic_ms": ts * 100, "ping_ms": 50, "read_ms": 1,
            "bid": price - spread / 2, "ask": price + spread / 2, "source": "test"}


class EngineTests(unittest.TestCase):
    def test_wait_until_rule_has_enough_quotes(self):
        result = Engine().on_quote(quote(1, 2000))
        self.assertEqual([b["signal"] for b in result["bots"]], ["wait"] * 3)
        self.assertEqual(result["central"]["signal"], "wait")

    def test_breakout_waits_for_21_quotes(self):
        engine = Engine()
        for i in range(20):
            result = engine.on_quote(quote(i + 1, 2000 + i))
        self.assertEqual(next(b for b in result["bots"] if b["name"] == "breakout")["signal"], "wait")
        result = engine.on_quote(quote(21, 2020))
        self.assertEqual(next(b for b in result["bots"] if b["name"] == "breakout")["signal"], "buy")

    def test_no_same_quote_reentry_and_rejects_spread_wider_than_stop(self):
        engine = Engine({"stop_distance": 1})
        p = engine._portfolio()
        engine._step(p, {"signal": "buy"}, 100, 100.2, "test", 1, 50)
        engine._step(p, {"signal": "buy"}, 98, 98.2, "test", 51, 50)
        self.assertIsNotNone(p["position"])
        engine._step(p, {"signal": "buy"}, 97, 97.2, "test", 52, 50)
        self.assertIsNotNone(p["position"])
        engine._step(p, {"signal": "buy"}, 96, 96.2, "test", 102, 50)
        self.assertIsNone(p["position"])
        self.assertEqual(p["last_action"], "ปิดสถานะจำลอง")
        engine._step(p, {"signal": "buy"}, 100, 101, "test", 103, 50)
        self.assertIsNone(p["position"])
        self.assertIsNone(p["pending"])

    def test_risk_configuration_is_bounded(self):
        for config in ({"risk_fraction": 0.03}, {"history_size": True}):
            with self.assertRaises(ValueError):
                Engine(config)

    def test_entry_waits_for_ping_deadline_and_fills_at_later_quote(self):
        engine = Engine({"stop_distance": 10})
        for i in range(20):
            result = engine.on_quote(quote(i + 1, 2000 + i))
        trend = next(b for b in result["bots"] if b["name"] == "trend")
        self.assertIsNone(trend["position"])
        self.assertEqual(trend["action"], "ตั้งรอเข้าจำลอง")
        result = engine.on_quote(quote(21, 2025))
        trend = next(b for b in result["bots"] if b["name"] == "trend")
        self.assertEqual(trend["position"]["entry"], result["ask"])
        self.assertEqual(result["ping_ms"], 50)
        self.assertEqual(result["read_ms"], 1)

    def test_unknown_ping_blocks_new_entry_but_keeps_quote_visible(self):
        engine = Engine({"stop_distance": 10})
        for i in range(20):
            q = quote(i + 1, 2000 + i)
            q["ping_ms"] = None
            result = engine.on_quote(q)
        trend = next(b for b in result["bots"] if b["name"] == "trend")
        self.assertIsNone(trend["position"])
        self.assertEqual(trend["action"], "งดเข้าเพราะไม่มีค่า ping")

    def test_broker_clock_offset_does_not_change_execution_timing(self):
        a, b = Engine({"stop_distance": 10}), Engine({"stop_distance": 10})
        for i in range(20):
            q = quote(i + 1, 2000 + i)
            qa, qb = {**q, "broker_timestamp_ms": 1}, {**q, "broker_timestamp_ms": 9_999_999_999}
            ra, rb = a.on_quote(qa), b.on_quote(qb)
        ra, rb = a.on_quote(quote(21, 2025) | {"broker_timestamp_ms": 1}), b.on_quote(quote(21, 2025) | {"broker_timestamp_ms": 9_999_999_999})
        ta = next(x for x in ra["bots"] if x["name"] == "trend")
        tb = next(x for x in rb["bots"] if x["name"] == "trend")
        self.assertEqual(ta["position"], tb["position"])

    def test_validates_bad_and_nonchronological_quotes(self):
        engine = Engine()
        with self.assertRaises(ValueError):
            engine.on_quote({**quote(1, 2000), "bid": float("nan")})
        engine.on_quote(quote(2, 2000))
        same_utc_ms = quote(2, 2000) | {"monotonic_ms": 201}
        engine.on_quote(same_utc_ms)
        with self.assertRaises(ValueError):
            engine.on_quote(quote(3, 2000) | {"monotonic_ms": 200})

    def test_bid_ask_entry_and_mark_include_spread_once(self):
        engine = Engine({"stop_distance": 10})
        for i in range(21):
            result = engine.on_quote(quote(i + 1, 2000 + i))
        trend = next(b for b in result["bots"] if b["name"] == "trend")
        self.assertEqual(trend["position"]["side"], "buy")
        self.assertAlmostEqual(trend["position"]["entry"], result["ask"])
        self.assertAlmostEqual(trend["unrealized_pnl"], (result["bid"] - result["ask"]) * trend["position"]["units"])

    def test_stop_gap_fills_at_observed_bid(self):
        engine = Engine({"stop_distance": 1, "target_distance": 2})
        p = engine._portfolio()
        engine._step(p, {"signal": "buy"}, 100, 100.2, "test", 1, 50)
        engine._step(p, {"signal": "buy"}, 100, 100.2, "test", 51, 50)
        engine._step(p, {"signal": "wait"}, 97, 97.2, "test", 52, 50)
        self.assertEqual(p["closed_trades"], 0)
        engine._step(p, {"signal": "wait"}, 95, 95.2, "test", 102, 50)
        self.assertEqual(p["closed_trades"], 1)
        self.assertAlmostEqual(p["pnl"], (95 - 100.2) * 2.5)

    def test_bot_portfolios_are_independent(self):
        engine = Engine({"stop_distance": 10})
        for i in range(21):
            result = engine.on_quote(quote(i + 1, 2000 + i))
        bots = {b["name"]: b for b in result["bots"]}
        self.assertEqual(len({b["position"]["entry"] for b in bots.values() if b["position"]}), 1)
        bots["trend"]["position"]["units"] = -100
        self.assertNotEqual(engine.bots["trend"]["position"]["units"], -100)
        self.assertEqual(engine.central["closed_trades"], 0)


if __name__ == "__main__":
    unittest.main()
