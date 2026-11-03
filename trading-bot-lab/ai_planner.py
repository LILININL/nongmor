"""Structured, text-only Claude Code planner. It creates proposals, never orders."""
from collections import deque
import hashlib
import json
import math
import os
import subprocess
import threading


CLAUDE_EXE = r"C:\Users\INFR\AppData\Roaming\npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe"
PLANNER_VERSION = "claude-cli-plan-v6"
ROLES = ("market structure analyst", "risk and execution reviewer", "independent strategy researcher")
ROLE_TASKS = {
    ROLES[0]: "Test a directional continuation or pullback hypothesis against the current bars; a breakout is optional.",
    ROLES[1]: "Manage existing experiments first. If flat, design an executable experiment using spread, volatility and margin; you are not a veto-only reviewer.",
    ROLES[2]: "Independently challenge the prevailing interpretation. Consider a range, reversal or other alternative; do not copy prior abstentions.",
}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "action": {"type": "string", "enum": ["open", "close", "modify", "wait"]},
        "strategy": {"type": "string", "maxLength": 40},
        "hypothesis": {"type": "string", "maxLength": 80},
        "reason": {"type": "string", "maxLength": 80},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "volume": {"type": ["number", "null"]},
        "side": {"type": ["string", "null"], "enum": ["buy", "sell", None]},
        "sl": {"type": ["number", "null"]}, "tp": {"type": ["number", "null"]},
        "ticket": {"type": ["string", "integer", "null"]},
    },
    "required": ["action", "strategy", "hypothesis", "reason", "confidence", "volume", "side", "sl", "tp", "ticket"],
}
_TEXT_ONLY = (
    "You operate a user-authorized DEMO experiment, not an investment recommendation. "
    "Return one executable demo plan as JSON matching the schema. The objective is to collect testable trade outcomes "
    "and revise hypotheses, not to wait for proof of profitability. When flat, evaluate a concrete experiment with "
    "an entry now, falsifiable exit and broker-valid size. Choose open when that experiment is supported by the supplied "
    "data even if its edge is uncertain. Waiting remains allowed for a specific current reason; do not require a "
    "closed-bar breakout for every strategy or force a trade merely to end a wait streak. "
    "Consider any strategy. Averaging, recovery and "
    "increasing positions may be considered, never forced; add no lot/risk caps beyond broker symbol rules. "
    "Confidence is not proof of profit. Never alter foreign positions or claim profitability. Use buy/sell and sl/tp. "
    "Strategy is a short identifier (40 chars max); Thai hypothesis and reason are short phrases (80 chars max each). "
    "timestamp_ms is local receipt time; broker_timestamp_ms is opaque broker time; never compare/subtract them. "
    "ping_ms is round-trip, not one-way or execution latency. M1 time is broker epoch seconds, not local UTC ms."
    " Cost ratios in market_summary are arithmetic observations, not a trading signal. Compare spread to the intended "
    "holding horizon and exit distance, not only the last M1 bar. If waiting, state a concrete missing condition "
    "or price level, rather than repeating 'no clear trigger'. Do not repeat the same abstention without re-evaluation."
)
INSTRUMENT_FIELDS = ("symbol", "volume_min", "volume_step", "volume_max", "digits", "tick_size", "stops_level", "point", "contract_size")
ACCOUNT_FIELDS = ("balance", "equity", "margin_free", "currency", "leverage")
POSITION_FIELDS = ("ticket", "side", "type", "volume", "entry", "sl", "tp", "profit", "swap", "pnl")
BAR_FIELDS = ("time", "timestamp_ms", "open", "high", "low", "close", "tick_volume", "spread")
EVENT_FIELDS = ("utc", "event")
PAYLOAD_FIELDS = ("timestamp_ms", "ticket", "decision_id", "strategy", "action", "symbol", "status", "retcode",
                  "requested_volume", "fill_volume", "fill_price", "external_retcode", "elapsed_ms", "reason",
                  "broker_comment", "side", "volume", "entry", "price", "type", "profit", "commission", "swap",
                  "fee", "pnl", "fees", "actual_volume", "execution_result", "reject_reason", "time_msc", "order", "deal")
PLAN_FIELDS = ("action", "strategy", "hypothesis", "reason", "confidence", "side", "volume", "sl", "tp", "ticket", "decision_id")
INTENT_FIELDS = ("decision_id", "strategy", "action", "symbol")
REQUEST_FIELDS = ("action", "type", "symbol", "volume", "price", "sl", "tp", "position", "deviation", "type_time", "type_filling")
RESULT_FIELDS = ("decision_id", "status", "retcode", "order", "deal", "requested_volume", "fill_volume", "fill_price",
                 "broker_comment", "external_retcode", "elapsed_ms", "reason", "profit", "commission", "swap", "fee")
DEAL_FIELDS = ("ticket", "position_id", "time_msc", "type", "entry", "volume", "price", "profit", "commission", "swap", "fee", "reason")


class AIPlanner:
    def __init__(self, executable=CLAUDE_EXE, timeout=60):
        self.executable = executable
        self.timeout = timeout
        self._roles = deque(ROLES)
        self._lock = threading.Lock()
        self._processes = set()
        self._closed = False

    def propose(self, context, role=None):
        """Return {ok, plan, planner_version, decision_hash}; failures never become signals."""
        if self._closed:
            return self._error("planner closed")
        safe_context = self._context(context)
        if safe_context is None:
            return self._error("invalid context")
        if not self._auth_verified():
            return self._error("subscription-only Claude.ai authentication not verified; no request sent")
        if role is None:
            with self._lock:
                role = self._roles[0]
                self._roles.rotate(-1)
        if role not in ROLES:
            return self._error("invalid role")
        prompt = "Review as " + role + ". " + ROLE_TASKS[role] + " Use only this context; return one plan:\n" + json.dumps(safe_context, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        args = [self.executable, "-p", "--model", "haiku", "--safe-mode", "--restricted", "--tools", "", "--strict-mcp-config",
                "--mcp-config", '{"mcpServers":{}}', "--disallowedTools", "mcp__*", "--setting-sources", "",
                "--system-prompt", _TEXT_ONLY, "--output-format", "json", "--json-schema",
                json.dumps(SCHEMA, separators=(",", ":"))]
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("ANTHROPIC_", "CLAUDE_")) and k.upper() != "CLAUDECODE"}
        kwargs = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
                  "text": True, "encoding": "utf-8", "errors": "replace", "env": env, "shell": False}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = None
        try:
            proc = subprocess.Popen(args, **kwargs)
            with self._lock:
                if self._closed:
                    proc.kill()
                    return self._error("planner closed")
                self._processes.add(proc)
            stdout, _ = proc.communicate(prompt, timeout=self.timeout)
            if proc.returncode != 0:
                return self._error("Claude Code unavailable or request failed; no proposal returned")
            plan = self._parse(stdout)
            if plan is None:
                return self._error("invalid structured proposal")
            if plan["action"] in ("close", "modify") and plan["ticket"] not in {
                    p.get("ticket") for p in safe_context["own_positions"]}:
                return self._error("proposal references no owned position")
            if plan["action"] == "open" and plan["ticket"] is not None:
                return self._error("open proposal cannot target an existing ticket")
            encoded = json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            return {"ok": True, "plan": plan, "role": role, "planner_version": PLANNER_VERSION,
                    "decision_hash": hashlib.sha256(encoded).hexdigest()}
        except subprocess.TimeoutExpired:
            if proc:
                proc.kill()
                try:
                    proc.communicate()
                except (OSError, subprocess.TimeoutExpired):
                    pass
            return self._error("planner timed out; no proposal returned")
        except OSError:
            return self._error("Claude Code could not start; no proposal returned")
        finally:
            if proc:
                with self._lock:
                    self._processes.discard(proc)

    def close(self):
        with self._lock:
            self._closed = True
            for proc in tuple(self._processes):
                try:
                    proc.kill()
                except OSError:
                    pass

    @staticmethod
    def _context(context):
        if not isinstance(context, dict):
            return None
        quotes = context.get("quotes", [])
        bars = context.get("bars_m1", [])
        executions = context.get("execution_history", context.get("outcomes", []))
        instrument = context.get("instrument", {})
        account = context.get("account", context.get("demo", {}))
        own = context.get("own_positions", [])
        foreign = context.get("foreign_positions", [])
        if (not all(isinstance(v, list) for v in (quotes, bars, executions, own, foreign))
                or not all(isinstance(v, dict) for v in (instrument, account))):
            return None
        safe_quotes = [{k: q[k] for k in ("timestamp_ms", "broker_timestamp_ms", "bid", "ask", "symbol", "source", "ping_ms", "read_ms") if k in q}
                       for q in quotes[-60:] if isinstance(q, dict)]
        safe_bars = [{k: row[k] for k in BAR_FIELDS if k in row} for row in bars[-100:] if isinstance(row, dict)]
        safe_instrument = {k: instrument[k] for k in INSTRUMENT_FIELDS if k in instrument}
        safe_account = {k: account[k] for k in ACCOUNT_FIELDS if k in account}
        safe_own = [{k: p[k] for k in POSITION_FIELDS if k in p} for p in own if isinstance(p, dict)]
        own_tickets = {p.get("ticket") for p in safe_own}
        safe_foreign = []
        for p in foreign:
            if isinstance(p, dict):
                row = {k: p[k] for k in ("side", "type", "volume", "profit", "swap", "pnl") if k in p}
                if "ticket" in p:
                    row["ticket"] = "foreign-" + hashlib.sha256(str(p["ticket"]).encode()).hexdigest()[:10]
                safe_foreign.append(row)
        # Accept the early single-position context but never forward account identifiers.
        if not own and isinstance(account.get("position"), dict):
            p = account["position"]
            safe_own.append({k: p[k] for k in POSITION_FIELDS if k in p})
            own_tickets = {safe_own[-1].get("ticket")}

        def scrub_id(row, key):
            if key in row and row[key] is not None and not any(row[key] == ticket for ticket in own_tickets):
                row[key] = "ref-" + hashlib.sha256(str(row[key]).encode()).hexdigest()[:10]

        def select(obj, fields):
            return {k: obj[k] for k in fields if k in obj}

        def trim(row, field, limit):
            if isinstance(row.get(field), str):
                row[field] = row[field][:limit].rstrip()

        safe_executions = []
        waiting_count, last_wait, relevant = 0, None, []
        for item in executions:
            if not isinstance(item, dict):
                continue
            payload = item.get("payload") or {}
            plan = payload.get("plan") or {}
            if item.get("event") == "ai_decision" and plan.get("action") == "wait":
                waiting_count += 1
                last_wait = str(plan.get("reason", ""))[:80]
            else:
                relevant.append(item)
        for item in relevant[-9:]:
            if not isinstance(item, dict):
                continue
            event = select(item, EVENT_FIELDS)
            raw = item.get("payload")
            if not isinstance(raw, dict):
                raw = {k: v for k, v in item.items() if k not in EVENT_FIELDS}
            payload = select(raw, PAYLOAD_FIELDS)
            trim(payload, "strategy", 40)
            trim(payload, "hypothesis", 80)
            trim(payload, "reason", 160)
            for field, allowed in (("plan", PLAN_FIELDS), ("intent", INTENT_FIELDS), ("request", REQUEST_FIELDS),
                                   ("result", RESULT_FIELDS), ("deal", DEAL_FIELDS)):
                if isinstance(raw.get(field), dict):
                    nested = select(raw[field], allowed)
                    trim(nested, "strategy", 40)
                    trim(nested, "hypothesis", 80)
                    trim(nested, "reason", 80 if field == "plan" else 160)
                    if field == "intent" and isinstance(raw[field].get("request"), dict):
                        nested["request"] = select(raw[field]["request"], REQUEST_FIELDS)
                    if field == "request" and nested.get("type") in (0, 1, "buy", "sell"):
                        nested["side"] = {0: "buy", 1: "sell"}.get(nested["type"], nested["type"])
                    scrub_id(nested, "ticket")
                    scrub_id(nested, "position")
                    if isinstance(nested.get("request"), dict):
                        if nested["request"].get("type") in (0, 1, "buy", "sell"):
                            nested["request"]["side"] = {0: "buy", 1: "sell"}.get(nested["request"]["type"], nested["request"]["type"])
                        scrub_id(nested["request"], "position")
                    payload[field] = nested
            scrub_id(payload, "ticket")
            scrub_id(payload, "position")
            event["payload"] = payload
            safe_executions.append(event)
        performance = {}
        net_pnl = context.get("booked_net_pnl", context.get("net_pnl"))
        if net_pnl is not None:
            if isinstance(net_pnl, bool) or not isinstance(net_pnl, (int, float)) or not math.isfinite(net_pnl):
                return None
            performance["booked_net_pnl"] = net_pnl
        result = {"instrument": safe_instrument, "account": safe_account, "quotes": safe_quotes,
                  "bars_m1": safe_bars, "own_positions": safe_own, "foreign_positions": safe_foreign,
                  "execution_history": safe_executions, "performance": performance,
                  "recent_abstentions": {"count_in_recent_history": waiting_count, "last_reason": last_wait}}
        if safe_quotes and safe_bars:
            try:
                spread = float(safe_quotes[-1]["ask"]) - float(safe_quotes[-1]["bid"])
                highs = [float(bar["high"]) for bar in safe_bars]
                lows = [float(bar["low"]) for bar in safe_bars]
                closes = [float(bar["close"]) for bar in safe_bars]
                if spread < 0 or any(high < low for high, low in zip(highs, lows)):
                    return None
                ranges = [high - low for high, low in zip(highs, lows)]
                mean_range = sum(ranges) / len(ranges)
                result["market_summary"] = {"bar_count": len(closes), "spread_price": round(spread, 6),
                    "mean_m1_range": round(mean_range, 6), "observed_range": round(max(highs) - min(lows), 6),
                    "spread_over_mean_m1_range": round(spread / mean_range, 4) if mean_range > 0 else None,
                    "close_change_5_bars": round(closes[-1] - closes[-6], 6) if len(closes) >= 6 else None,
                    "close_change_15_bars": round(closes[-1] - closes[-16], 6) if len(closes) >= 16 else None}
            except (TypeError, KeyError, ValueError, OverflowError):
                return None
        try:
            while len(json.dumps(result, ensure_ascii=False, allow_nan=False)) > 24000:
                # Keep current exposure and the newest evidence; full history stays in the journal.
                if len(safe_executions) > 3:
                    safe_executions.pop(0)
                elif len(safe_quotes) > 10:
                    safe_quotes.pop(0)
                elif len(safe_bars) > 10:
                    safe_bars.pop(0)
                else:
                    return None
        except (TypeError, ValueError):
            return None
        return result

    def _auth_verified(self):
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("ANTHROPIC_", "CLAUDE_")) and k.upper() != "CLAUDECODE"}
        kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace",
                  "timeout": 10, "env": env, "shell": False}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            # CLI auth status defaults to JSON for the installed version.
            result = subprocess.run([self.executable, "auth", "status"], **kwargs)
            status = json.loads(result.stdout) if result.returncode == 0 else {}
            return (status.get("loggedIn") is True and status.get("authMethod") == "claude.ai"
                    and status.get("apiProvider") == "firstParty"
                    and str(status.get("subscriptionType", "")).lower() in ("pro", "max", "ultra"))
        except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
            return False

    @staticmethod
    def _parse(stdout):
        try:
            outer = json.loads(stdout)
            plan = outer.get("structured_output", outer) if isinstance(outer, dict) else None
            if isinstance(plan, str):
                plan = json.loads(plan)
            if not isinstance(plan, dict) or set(plan) != set(SCHEMA["properties"]):
                return None
            if plan["action"] not in ("open", "close", "modify", "wait"):
                return None
            if not all(isinstance(plan[k], str) and plan[k] for k in ("strategy", "hypothesis", "reason")):
                return None
            if len(plan["strategy"]) > 40 or len(plan["hypothesis"]) > 80 or len(plan["reason"]) > 80:
                return None
            if not isinstance(plan["confidence"], (int, float)) or isinstance(plan["confidence"], bool) or not math.isfinite(plan["confidence"]) or not 0 <= plan["confidence"] <= 1:
                return None
            if plan["side"] not in (None, "buy", "sell"):
                return None
            for key in ("volume", "sl", "tp"):
                value = plan[key]
                if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)):
                    return None
            if plan["action"] == "open" and (plan["side"] is None or plan["volume"] is None or plan["volume"] <= 0):
                return None
            if plan["action"] in ("close", "modify") and plan["ticket"] is None:
                return None
            if plan["action"] == "modify" and plan["sl"] is None and plan["tp"] is None:
                return None
            if plan["ticket"] is not None and (isinstance(plan["ticket"], bool) or not isinstance(plan["ticket"], (str, int))):
                return None
            return plan
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    @staticmethod
    def _error(message):
        return {"ok": False, "error": message, "planner_version": PLANNER_VERSION}
