import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import ai_planner
from ai_planner import AIPlanner


def valid_plan(**overrides):
    result = {"action": "open", "strategy": "free-form idea", "hypothesis": "price may rise",
              "reason": "sample only", "confidence": 0.4, "volume": 0.02, "side": "buy",
              "sl": None, "tp": None, "ticket": None}
    result.update(overrides)
    return result


AUTH = SimpleNamespace(returncode=0, stdout=json.dumps({"loggedIn": True, "authMethod": "claude.ai",
                                                        "apiProvider": "firstParty", "subscriptionType": "pro"}))


class FakeProcess:
    def __init__(self, response, returncode=0):
        self.stdout_text = response
        self.returncode = returncode
        self.args = None
        self.kwargs = None
        self.input_text = None
        self.killed = False

    def communicate(self, input=None, timeout=None):
        self.input_text = input
        return self.stdout_text, ""

    def kill(self):
        self.killed = True


class PlannerTests(unittest.TestCase):
    def test_wait_history_is_summarized_while_executed_trade_feedback_remains(self):
        waits = [{"event": "ai_decision", "payload": {"plan": valid_plan(action="wait", reason="no old trigger")}} for _ in range(20)]
        feedback = {"event": "demo_order_result", "payload": {"status": "done", "fill_volume": 0.02, "fill_price": 2000}}
        safe = AIPlanner._context({"execution_history": [feedback, *waits]})
        self.assertEqual(safe["recent_abstentions"]["count_in_recent_history"], 20)
        self.assertEqual(safe["recent_abstentions"]["last_reason"], "no old trigger")
        self.assertEqual(len(safe["execution_history"]), 1)
        self.assertEqual(safe["execution_history"][0]["payload"]["fill_volume"], 0.02)

    def test_market_summary_measures_cost_and_motion_without_inventing_a_signal(self):
        bars = [{"high": 101+i, "low": 99+i, "close": 100+i} for i in range(16)]
        safe = AIPlanner._context({"quotes": [{"bid": 115, "ask": 115.4}], "bars_m1": bars})
        summary = safe["market_summary"]
        self.assertEqual(summary["mean_m1_range"], 2)
        self.assertEqual(summary["spread_price"], 0.4)
        self.assertEqual(summary["spread_over_mean_m1_range"], 0.2)
        self.assertEqual(summary["close_change_5_bars"], 5)
        self.assertEqual(summary["close_change_15_bars"], 15)
        self.assertNotIn("signal", summary)
        self.assertIsNone(AIPlanner._context({"quotes": [{"bid": 2, "ask": 1}], "bars_m1": bars}))

    def test_role_tasks_differ_and_wait_is_still_a_valid_plan(self):
        self.assertEqual(len(set(ai_planner.ROLE_TASKS.values())), 3)
        self.assertIn("not a veto-only", ai_planner.ROLE_TASKS[ai_planner.ROLES[1]])
        self.assertIsNotNone(AIPlanner._parse(json.dumps(valid_plan(action="wait", volume=None, side=None))))

    def test_long_running_thai_history_is_trimmed_without_losing_exposure(self):
        history = [{"event": "ai_decision", "payload": {"decision_id": str(i),
                    "plan": valid_plan(reason="เหตุผลสำหรับทดลอง " * 160)}} for i in range(15)]
        safe = AIPlanner._context({"execution_history": history,
                                  "own_positions": [{"ticket": 7, "volume": 0.02}],
                                  "booked_net_pnl": -2.5})
        self.assertIsNotNone(safe)
        self.assertLessEqual(len(json.dumps(safe, ensure_ascii=False)), 24000)
        self.assertLess(len(safe["execution_history"]), len(history))
        self.assertEqual(safe["execution_history"][-1]["payload"]["decision_id"], "14")
        self.assertEqual(len(safe["execution_history"]), 9)
        self.assertLessEqual(len(safe["execution_history"][-1]["payload"]["plan"]["reason"]), 80)
        self.assertGreater(len(history[-1]["payload"]["plan"]["reason"]), 80)
        self.assertEqual(safe["own_positions"][0]["ticket"], 7)
        self.assertEqual(safe["performance"]["booked_net_pnl"], -2.5)
        process = FakeProcess(json.dumps({"structured_output": valid_plan(action="wait", side=None, volume=None)}))
        with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=process) as popen:
            self.assertTrue(AIPlanner().propose({"execution_history": history,
                                                "own_positions": [{"ticket": 7, "volume": 0.02}],
                                                "booked_net_pnl": -2.5})["ok"])
        self.assertLess(len(process.input_text), len(json.dumps(history, ensure_ascii=False)))
        self.assertNotIn(ai_planner._TEXT_ONLY, process.input_text)
        self.assertEqual(popen.call_args.args[0].count(ai_planner._TEXT_ONLY), 1)
        prompt_data = json.loads(process.input_text.partition("Use only this context; return one plan:\n")[2])
        self.assertEqual(len(prompt_data["execution_history"]), 9)

    def test_structured_proposal_is_hashed_and_context_is_anonymized(self):
        process = FakeProcess(json.dumps({"structured_output": valid_plan()}))
        with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=process) as popen:
            result = AIPlanner().propose({
                "quotes": [{"timestamp_ms": 7, "bid": 2000, "ask": 2001, "private": "drop"}],
                "instrument": {"symbol": "XAUUSD", "volume_min": 0.01, "volume_step": 0.01, "volume_max": 10,
                                "digits": 2, "tick_size": 0.01, "stops_level": 0, "point": 0.01,
                                "contract_size": 100, "account_id": "drop"},
                "account": {"equity": 1000, "margin_free": 900, "currency": "USD", "leverage": 100, "account_id": "drop"},
                "own_positions": [{"ticket": 7, "side": "buy", "volume": 0.01, "entry": 2000, "sl": 0,
                                    "tp": 0, "profit": 2, "swap": -0.1, "secret": "drop"}],
                "foreign_positions": [{"ticket": 88, "side": "sell", "volume": 0.02, "profit": -1,
                                        "swap": 0, "secret": "drop"}],
                "bars_m1": [{"time": 1760000000, "open": 1, "high": 2, "low": 1, "close": 2,
                             "tick_volume": 50, "spread": 12}],
                "execution_history": [
                    {"utc": "2026-11-03T00:59:00+00:00", "event": "ai_decision", "payload": {
                        "decision_id": "d0", "role": "market structure analyst", "plan": {
                            "action": "open", "strategy": "mean drift", "hypothesis": "test hypothesis",
                            "reason": "test", "confidence": 0.4, "side": "buy", "volume": 0.01,
                            "sl": None, "tp": None, "ticket": None, "account_id": "drop"}, "secret": "drop"}},
                    {"utc": "2026-11-03T01:00:00+00:00", "event": "demo_order_intent", "payload": {
                        "decision_id": "d1", "strategy": "sample", "action": "open", "symbol": "XAUUSD",
                        "request": {"action": 1, "type": 0, "volume": 0.02, "price": 2001, "sl": 1999,
                                    "tp": 2004, "secret": "drop"}, "secret": "drop"}},
                    {"utc": "2026-11-03T01:00:01+00:00", "event": "demo_order_result", "payload": {
                        "decision_id": "d1", "status": "done", "retcode": 10009, "requested_volume": 0.02,
                        "fill_volume": 0.02, "fill_price": 2001, "commission": -0.1, "swap": -0.2,
                        "profit": 3, "secret": "drop"}},
                    {"utc": "2026-11-03T01:00:02+00:00", "event": "demo_deal", "payload": {
                        "ticket": 7, "position_id": 7, "volume": 0.02, "price": 2001, "profit": 3,
                        "commission": -0.1, "swap": -0.2, "fee": -0.05, "secret": "drop"}},
                    {"utc": "2026-11-03T01:00:03+00:00", "event": "execution_feedback", "payload": {
                        "decision_id": "d1", "intent": {"action": "open", "strategy": "sample", "symbol": "XAUUSD",
                            "request": {"type": 1, "volume": 0.02, "position": 88}},
                        "result": {"status": "done", "retcode": 10009, "fill_volume": 0.02,
                            "profit": 3, "commission": -0.1, "fee": -0.05}}},
                ],
                "booked_net_pnl": 2.65,
                "private": "drop",
            })
        self.assertTrue(result["ok"])
        self.assertIn(result["role"], ai_planner.ROLES)
        self.assertEqual(len(result["decision_hash"]), 64)
        self.assertEqual(result["plan"]["volume"], 0.02)
        self.assertNotIn("drop", process.input_text)
        self.assertNotIn("account_id", process.input_text)
        for field in ("volume_min", "margin_free", "own_positions", "foreign_positions", "bars_m1",
                      "contract_size", "execution_history", "fill_price", "decision_id", "commission", "fee",
                      "booked_net_pnl", '"time"', "spread"):
            self.assertIn(field, process.input_text)
        context_json = process.input_text.partition("Use only this context; return one plan:\n")[2]
        safe_context = json.loads(context_json)
        self.assertEqual(safe_context["instrument"]["contract_size"], 100)
        self.assertEqual(safe_context["performance"]["booked_net_pnl"], 2.65)
        events = {e["event"]: e for e in safe_context["execution_history"]}
        self.assertEqual(events["ai_decision"]["payload"]["plan"]["hypothesis"], "test hypothesis")
        self.assertEqual(events["demo_order_intent"]["payload"]["request"]["side"], "buy")
        self.assertEqual(events["execution_feedback"]["payload"]["result"]["commission"], -0.1)
        self.assertEqual(safe_context["own_positions"][0]["profit"], 2)
        self.assertNotEqual(safe_context["foreign_positions"][0]["ticket"], 88)
        self.assertEqual(safe_context["bars_m1"][0]["time"], 1760000000)
        args = popen.call_args.args[0]
        self.assertIn("haiku", args)
        self.assertIn("--safe-mode", args)
        self.assertIn("--restricted", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertIn("--json-schema", args)
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertFalse(popen.call_args.kwargs["shell"])

    def test_output_lengths_are_schema_and_parser_limited(self):
        schema_fields = ai_planner.SCHEMA["properties"]
        self.assertEqual(schema_fields["strategy"]["maxLength"], 40)
        self.assertEqual(schema_fields["hypothesis"]["maxLength"], 80)
        self.assertEqual(schema_fields["reason"]["maxLength"], 80)
        for key, value in (("strategy", "x" * 41), ("hypothesis", "x" * 81), ("reason", "x" * 81)):
            self.assertIsNone(AIPlanner._parse(json.dumps(valid_plan(**{key: value}))))

    def test_missing_ping_and_nonfinite_decisions_do_not_become_plans(self):
        for plan in (valid_plan(volume=0), valid_plan(confidence=float("nan")), valid_plan(action="other"),
                     valid_plan(side="long"), valid_plan(action="close", ticket=None)):
            with self.subTest(plan=plan):
                process = FakeProcess(json.dumps({"structured_output": plan}, allow_nan=True))
                with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=process):
                    self.assertFalse(AIPlanner().propose({"quotes": [], "demo": {}, "outcomes": []})["ok"])

    def test_context_errors_cli_errors_and_timeout_are_explicit_failures(self):
        self.assertFalse(AIPlanner().propose({"quotes": float("nan")})["ok"])
        process = FakeProcess("", returncode=1)
        with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=process):
            self.assertFalse(AIPlanner().propose({"quotes": [], "demo": {}, "outcomes": []})["ok"])

        class TimeoutProcess(FakeProcess):
            def communicate(self, input=None, timeout=None):
                raise ai_planner.subprocess.TimeoutExpired("claude", timeout)

        timeout_process = TimeoutProcess("")
        with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=timeout_process):
            self.assertFalse(AIPlanner().propose({"quotes": [], "demo": {}, "outcomes": []})["ok"])
        self.assertTrue(timeout_process.killed)

    def test_auth_failure_prevents_any_model_subprocess(self):
        bad_auth = SimpleNamespace(returncode=0, stdout=json.dumps({"loggedIn": True, "authMethod": "apiKey",
                                                                    "apiProvider": "firstParty", "subscriptionType": "pro"}))
        with patch.object(ai_planner.subprocess, "run", return_value=bad_auth) as auth_run, patch.object(ai_planner.subprocess, "Popen") as popen:
            result = AIPlanner().propose({"quotes": [], "demo": {}, "outcomes": []})
        self.assertFalse(result["ok"])
        popen.assert_not_called()
        self.assertEqual(auth_run.call_args.args[0][-2:], ["auth", "status"])

    def test_close_requires_an_owned_ticket(self):
        owned = {"quotes": [], "demo": {}, "own_positions": [{"ticket": 12, "type": "buy", "volume": 0.1}], "outcomes": []}
        for ticket, expected in ((12, True), (13, False)):
            process = FakeProcess(json.dumps({"structured_output": valid_plan(action="close", side=None,
                                                                              volume=None, ticket=ticket)}))
            with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", return_value=process):
                self.assertEqual(AIPlanner().propose(owned)["ok"], expected)

    def test_rotates_roles_sequentially(self):
        prompts = []
        class RoleProcess(FakeProcess):
            def communicate(self, input=None, timeout=None):
                prompts.append(input)
                return self.stdout_text, ""

        with patch.object(ai_planner.subprocess, "run", return_value=AUTH), patch.object(ai_planner.subprocess, "Popen", side_effect=lambda *a, **k: RoleProcess(json.dumps({"structured_output": valid_plan(action="wait", side=None, volume=None)}))):
            planner = AIPlanner()
            for _ in ai_planner.ROLES:
                self.assertTrue(planner.propose({"quotes": [], "demo": {}, "outcomes": []})["ok"])
        for role in ai_planner.ROLES:
            self.assertIn(role, "\n".join(prompts))


if __name__ == "__main__":
    unittest.main()
