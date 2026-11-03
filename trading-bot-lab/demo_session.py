"""One demo account, one durable order journal, one text-only planner at a time."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from ai_planner import AIPlanner, ROLES
from demo_broker import DemoBroker
from auto_trading import enable_at_startup


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.pending = {}
        self.recent = deque(maxlen=30)
        self.seen_deals = set()
        self.net_pnl = 0.0
        self.position_ids = set()
        if self.path.exists():
            with self.path.open(encoding="utf-8") as source:
                for line in source:
                    try:
                        self._remember(json.loads(line))
                    except (ValueError, KeyError, TypeError) as exc:
                        raise RuntimeError("Log ไม่สมบูรณ์ ต้องตรวจผลคำสั่งก่อนส่งเพิ่ม") from exc

    def _remember(self, row):
        event, payload = row["event"], row["payload"]
        if event != "market_context":
            self.recent.append(row)
        key = payload.get("decision_id")
        if event == "demo_order_intent":
            self.pending[key] = payload
        elif event == "demo_order_result" and payload.get("status") in ("done", "rejected"):
            self.pending.pop(key, None)
        elif event == "demo_deal":
            ticket = payload["ticket"]
            if ticket not in self.seen_deals:
                self.seen_deals.add(ticket)
                self.position_ids.add(payload["position_id"])
                self.net_pnl += sum(float(payload.get(k, 0)) for k in ("profit", "commission", "swap", "fee"))

    def log(self, event, payload):
        row = {"utc": datetime.now(timezone.utc).isoformat(), "event": event, "payload": payload}
        encoded = json.dumps(row, ensure_ascii=False, allow_nan=False)
        with self.path.open("a", encoding="utf-8") as output:
            output.write(encoded + "\n")
            output.flush()
            os.fsync(output.fileno())
        self._remember(row)


class SingleInstance:
    def __init__(self, path):
        self.path = Path(path)
        self.file = None

    def __enter__(self):
        import msvcrt
        self.file = self.path.open("a+b")
        self.file.seek(0, 2)
        if self.file.tell() == 0:
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            self.file.close()
            raise RuntimeError("บอทเปิดทำงานอยู่แล้ว ให้ใช้หน้าต่างเดิม") from exc
        return self

    def __exit__(self, *args):
        import msvcrt
        self.file.seek(0)
        msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        self.file.close()


class DemoSession:
    def __init__(self, feed, data_dir, planner=None):
        self.mt5, self.symbol = feed._mt5, feed.symbol
        account = self.mt5.account_info()
        if account is None or account.trade_mode != self.mt5.ACCOUNT_TRADE_MODE_DEMO:
            raise RuntimeError("เปิดซื้อขายได้เฉพาะบัญชี Demo เท่านั้น")
        # Binding survives reconnects/restarts without writing the account number to logs.
        identity = hashlib.sha256(f"{account.server}:{account.login}".encode()).hexdigest()
        binding = Path(data_dir) / "demo-binding.json"
        if binding.exists():
            if json.loads(binding.read_text(encoding="utf-8"))["account"] != identity:
                raise RuntimeError("บัญชีเปลี่ยนจาก Demo ที่ผูกไว้ จึงไม่ส่งคำสั่ง")
        else:
            with binding.open("x", encoding="utf-8") as target:
                json.dump({"account": identity}, target)
        self.journal = Journal(Path(data_dir) / "demo-events.jsonl")
        self.broker = DemoBroker(self.mt5, account.login, self.journal.log,
                                 symbol=self.symbol, expected_server=account.server)
        self.startup = enable_at_startup(self.mt5, getattr(feed, "terminal_path", ""), self.broker._demo_account)
        self.journal.log("algo_startup", self.startup)
        self.planner = planner or AIPlanner()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="demo-planner")
        self.future = None
        self.quotes = deque(maxlen=60)
        self.agents = {}
        self.cycle = 0
        self.next_review = 0
        self.last_receipt = None
        self.status = self.startup["reason"] + " | รอราคาสดก่อนให้ AI วิเคราะห์"
        self.last_order = None
        self.responses = 0
        self.last_reply_ms = None
        self.planner_error = None
        self.last_error = None
        self.history_at = 0
        self.state = {"mode": "demo"}
        self._phase = None
        self._phase_since = time.monotonic()

    def _context(self, snapshot):
        info = self.mt5.symbol_info(self.symbol)
        positions = self.mt5.positions_get(symbol=self.symbol)
        bars = self.mt5.copy_rates_from_pos(self.symbol, self.mt5.TIMEFRAME_M1, 1, 30)
        if info is None or positions is None or bars is None:
            raise RuntimeError("ข้อมูลบริบทตลาดไม่ครบ ยังไม่ส่งให้ AI")
        own, foreign = [], []
        for p in positions:
            row = {"ticket": int(p.ticket), "side": "buy" if p.type == 0 else "sell",
                   "volume": float(p.volume), "entry": float(p.price_open), "sl": float(p.sl),
                   "tp": float(p.tp), "profit": float(p.profit), "swap": float(p.swap)}
            (own if p.magic == self.broker.MAGIC else foreign).append(row)
        names = ("time", "open", "high", "low", "close", "tick_volume", "spread")
        return {
            "instrument": {"symbol": self.symbol, "volume_min": info.volume_min,
                           "volume_step": info.volume_step, "volume_max": info.volume_max,
                           "digits": info.digits, "tick_size": info.trade_tick_size,
                           "stops_level": info.trade_stops_level, "point": info.point,
                           "contract_size": info.trade_contract_size},
            "account": {k: snapshot["account"].get(k) for k in
                        ("balance", "equity", "margin_free", "currency", "leverage")},
            "quotes": list(self.quotes), "bars_m1": [{k: row[k].item() for k in names} for row in bars],
            "own_positions": own, "foreign_positions": foreign,
            "execution_history": list(self.journal.recent),
            "net_pnl": self.journal.net_pnl,
        }

    def _collect_deals(self, snapshot):
        now = time.monotonic()
        if now - self.history_at < 5:
            return
        # Use the broker's numeric clock for the query window, without labeling it UTC.
        end = snapshot["broker_timestamp_ms"] / 1000 + 3600
        deals = self.mt5.history_deals_get(end - 86400 * 30, end)
        if deals is None:
            raise RuntimeError("อ่านประวัติ Demo ไม่สำเร็จ ยังไม่ตัดสินใจรอบใหม่")
        self.history_at = now
        ids = self.journal.position_ids | {int(d.position_id) for d in deals if d.magic == self.broker.MAGIC and d.symbol == self.symbol}
        for d in deals:
            if d.symbol != self.symbol or d.position_id not in ids or d.ticket in self.journal.seen_deals:
                continue
            names = ("ticket", "order", "position_id", "time_msc", "type", "entry", "volume",
                     "price", "profit", "commission", "swap", "fee", "reason")
            self.journal.log("demo_deal", {**{k: getattr(d, k, 0) for k in names},
                             "actor": "bot" if d.magic == self.broker.MAGIC else "external"})

    def tick(self, snapshot, quote):
        account = self.broker._demo_account(require_permissions=False)
        terminal = self.mt5.terminal_info()
        ready = (terminal is not None and terminal.trade_allowed and not terminal.tradeapi_disabled
                 and account.trade_allowed and account.trade_expert)
        now = time.monotonic()
        if quote is not None:
            self.last_receipt = now
            self.quotes.append(quote)
        self._collect_deals(snapshot)
        fresh = self.last_receipt is not None and now - self.last_receipt <= 3
        if not ready:
            self.status = "Algo Trading ปิดอยู่ หรือ MT5 ยังไม่อนุญาตซื้อขาย | รับราคาได้ แต่ยังไม่ส่งคำสั่ง"
        elif self.journal.pending:
            self.status = "ผลคำสั่งก่อนหน้ายังไม่ยืนยัน ตรวจ Log ก่อนส่งเพิ่ม"
        elif self.future is not None and self.future.done():
            completed = self.future
            self.future = None
            self.responses += 1
            self.last_reply_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            try:
                reply = completed.result()
            except Exception as exc:
                reply = {"ok": False, "error": str(exc)}
            if not reply.get("ok"):
                self.planner_error = str(reply.get("error", "ไม่ทราบสาเหตุ"))[:180]
                self.last_error = "Planner: " + self.planner_error
                self.status = "AI ยังไม่พร้อม"
                self.journal.log("planner_error", {"reason": self.last_error})
                self.next_review = now + 300
            else:
                self.planner_error = None
                plan = reply["plan"]
                decision_id = uuid.uuid4().hex
                self.agents[self.role] = {"name": self.role, **plan, "version": reply["decision_hash"][:10]}
                self.journal.log("ai_decision", {"decision_id": decision_id, "role": self.role,
                                  "planner_version": reply["planner_version"], "plan": plan,
                                  "context_id": self.context_id})
                if not fresh or now - self.review_started > 65:
                    self.status = "แผนหมดอายุหรือราคาหยุดอัปเดต รอประเมินใหม่"
                    self.journal.log("decision_expired", {"decision_id": decision_id, "reason": self.status})
                elif plan["action"] == "wait":
                    self.status = "กลยุทธ์รอสัญญาณ"
                else:
                    try:
                        self.last_order = self.broker.execute({**plan, "decision_id": decision_id})
                        self.status = self.last_order.get("reason", self.last_order["status"])
                        if self.last_order["status"] == "done":
                            self.last_error = None
                        elif self.last_order["status"] in ("rejected", "skipped", "unknown", "blocked"):
                            self.last_error = str(self.last_order.get("reason", self.last_order["status"]))[:180]
                        if self.last_order["status"] in ("rejected", "skipped"):
                            self.journal.log("execution_feedback", {"decision_id": decision_id, **self.last_order})
                    except (RuntimeError, ValueError, AttributeError, TypeError) as exc:
                        self.status = str(exc)
                        self.last_error = str(exc)[:180]
                        self.journal.log("execution_feedback", {"decision_id": decision_id, "reason": self.status})
                self.next_review = now + 60
        if ready and fresh and not self.journal.pending and self.future is None and now >= self.next_review:
            context = self._context(snapshot)
            self.context_id = uuid.uuid4().hex
            self.role = ROLES[self.cycle % len(ROLES)]
            self.cycle += 1
            self.journal.log("market_context", {"context_id": self.context_id, "context": context})
            self.review_started = now
            self.future = self.pool.submit(self.planner.propose, context, self.role)
            self.status = f"{self.role} กำลังวิเคราะห์ Demo"
        phase = ("paused" if not ready else "blocked" if self.journal.pending else
                 "analyzing" if self.future is not None else "waiting_data" if self.last_receipt is None else
                 "stale_feed" if not fresh else "retry" if self.planner_error else "waiting")
        if phase != self._phase:
            self._phase, self._phase_since = phase, now
        self.state = {"mode": "demo", "agents": list(self.agents.values()), "status": self.status,
                      "last_order": self.last_order, "net_pnl": self.journal.net_pnl,
                      "deals": len(self.journal.seen_deals), "startup": self.startup,
                      "algo_trading": bool(terminal and terminal.trade_allowed), "phase": phase,
                      "phase_age_seconds": round(max(0, now - self._phase_since), 1),
                      "response_count": self.responses, "round_count": self.cycle,
                      "next_review_seconds": round(max(0, self.next_review - now), 1),
                      "last_reply_ms": self.last_reply_ms,
                      "active_role": self.role if self.future is not None else None,
                      "last_error": self.last_error}
        return self.state

    def close(self):
        self.planner.close()
        self.pool.shutdown(wait=False, cancel_futures=True)
