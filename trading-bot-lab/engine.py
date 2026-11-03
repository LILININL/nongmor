"""Deterministic rule-based paper trading; no broker or order API is used."""
from collections import deque
from copy import deepcopy
import math


class Engine:
    def __init__(self, config=None):
        config = config or {}
        history_size = config.get("history_size", 60)
        if isinstance(history_size, bool) or not isinstance(history_size, int):
            raise ValueError("ขนาดประวัติราคาต้องเป็นจำนวนเต็ม")
        self.history = deque(maxlen=history_size)
        self.initial_balance = float(config.get("initial_balance", 1000.0))
        self.risk_fraction = float(config.get("risk_fraction", 0.0025))
        self.loss_cutoff = float(config.get("loss_cutoff", 0.02))
        self.stop_distance = float(config.get("stop_distance", 1.0))
        self.target_distance = float(config.get("target_distance", 1.5))
        if (self.initial_balance <= 0 or self.risk_fraction <= 0 or self.risk_fraction > self.loss_cutoff or not 0 < self.loss_cutoff < 1
                or self.stop_distance <= 0 or self.target_distance <= 0 or self.history.maxlen < 21
                or not all(math.isfinite(v) for v in (self.initial_balance, self.risk_fraction,
                                                       self.loss_cutoff, self.stop_distance, self.target_distance))):
            raise ValueError("ค่าตั้งต้นระบบจำลองไม่ถูกต้อง")
        self.log = deque(maxlen=100)
        self.last_timestamp = None
        self.last_monotonic = None
        self.last_quote = None
        self.bots = {name: self._portfolio() for name in ("trend", "breakout", "mean_reversion")}
        self.central = self._portfolio()

    def _portfolio(self):
        return {"balance": self.initial_balance, "position": None, "pending": None, "closed_trades": 0,
                "pnl": 0.0, "peak_equity": self.initial_balance, "drawdown": 0.0}

    def on_quote(self, quote):
        if not isinstance(quote, dict):
            raise ValueError("ข้อมูลราคาต้องอยู่ในรูปแบบออบเจ็กต์")
        try:
            ts, bid, ask = quote["timestamp_ms"], float(quote["bid"]), float(quote["ask"])
            mono = quote["monotonic_ms"]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("ข้อมูลราคาต้องมี timestamp_ms, bid และ ask") from exc
        if isinstance(ts, bool) or not isinstance(ts, int) or ts < 0:
            raise ValueError("timestamp_ms ต้องเป็นจำนวนเต็มไม่ติดลบ")
        if isinstance(mono, bool) or not isinstance(mono, int) or mono < 0:
            raise ValueError("monotonic_ms ต้องเป็นจำนวนเต็มไม่ติดลบ")
        if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
            raise ValueError("ราคา bid และ ask ต้องเป็นค่าบวกที่ถูกต้อง และ ask ต้องไม่น้อยกว่า bid")
        if not isinstance(quote.get("source"), str) or not quote["source"]:
            raise ValueError("ต้องระบุแหล่งข้อมูลราคา")
        if self.last_monotonic is not None and mono <= self.last_monotonic:
            raise ValueError("ปฏิเสธเวลาทำงานซ้ำหรือย้อนกลับ")
        ping = quote.get("ping_ms")
        if isinstance(ping, bool) or not isinstance(ping, (int, float)) or not math.isfinite(ping) or ping < 0:
            ping = None
        read_ms = quote.get("read_ms")
        if isinstance(read_ms, bool) or not isinstance(read_ms, (int, float)) or not math.isfinite(read_ms) or read_ms < 0:
            read_ms = None

        mid = bid / 2 + ask / 2
        self.last_timestamp = ts
        self.last_monotonic = mono
        self.last_quote = {"timestamp_ms": ts, "bid": bid, "ask": ask, "mid": mid,
                           "source": quote["source"], "symbol": quote.get("symbol", ""),
                           "broker_timestamp_ms": quote.get("broker_timestamp_ms"),
                           "monotonic_ms": mono, "ping_ms": ping, "read_ms": read_ms}
        self.history.append(mid)
        proposals = {name: self._signal(name) for name in self.bots}
        for name, portfolio in self.bots.items():
            self._step(portfolio, proposals[name], bid, ask, name, mono, ping)

        eligible = [(p["pnl"], name) for name, p in self.bots.items()
                    if p["closed_trades"] >= 20 and p["pnl"] > 0]
        if eligible:
            _, leader = max(eligible)
            central_signal = proposals[leader]
            reason = f"ติดตาม {leader} หลังมีรายการปิดอย่างน้อย 20 ครั้งและกำไรจำลองเป็นบวก"
        else:
            central_signal = {"signal": "wait", "reason": "หลักฐานกำไรจากรายการปิดยังไม่เพียงพอ"}
            reason = central_signal["reason"]
        self._step(self.central, central_signal, bid, ask, "central", mono, ping)
        self.log.append({"timestamp_ms": ts, "source": quote["source"], "mid": mid,
                         "bots": {n: p["signal"] for n, p in proposals.items()},
                         "central": self.central.get("last_signal", "wait")})
        return self._snapshot(proposals, reason)

    def _signal(self, name):
        h = list(self.history)
        if len(h) < (21 if name == "breakout" else 20):
            return {"signal": "wait", "reason": "รอข้อมูลราคาให้ครบก่อนประเมิน"}
        if name == "trend":
            change = h[-1] - h[-10]
            signal = "buy" if change > 0 else "sell" if change < 0 else "wait"
            return {"signal": signal, "reason": f"การเปลี่ยนแปลง 10 ราคา {change:.4f}"}
        if name == "breakout":
            prior = h[-21:-1]
            signal = "buy" if h[-1] > max(prior) else "sell" if h[-1] < min(prior) else "wait"
            return {"signal": signal, "reason": "ราคาเบรกกรอบ 20 ราคา" if signal != "wait" else "ราคายังอยู่ในกรอบ 20 ราคา"}
        avg = sum(h[-20:]) / 20
        signal = "sell" if h[-1] > avg + self.stop_distance else "buy" if h[-1] < avg - self.stop_distance else "wait"
        return {"signal": signal, "reason": f"ส่วนเบี่ยงเบนจากค่าเฉลี่ย 20 ราคา {h[-1] - avg:.4f}"}

    def _step(self, p, proposal, bid, ask, name, monotonic_ms, ping_ms):
        pos = p["position"]
        p["last_signal"] = proposal["signal"]
        if pos:
            exit_price = bid if pos["side"] == "buy" else ask
            crossed = (exit_price <= pos["stop"] or exit_price >= pos["target"]) if pos["side"] == "buy" else (exit_price >= pos["stop"] or exit_price <= pos["target"])
            unrealized = (exit_price - pos["entry"]) * pos["units"] * (1 if pos["side"] == "buy" else -1)
            loss_cut = p["balance"] + unrealized <= self.initial_balance * (1 - self.loss_cutoff)
            pending = p.get("pending")
            if pending and pending["type"] == "exit":
                if monotonic_ms >= pending["due_ms"]:
                    self._close(p, exit_price, name, pending["reason"])
                else:
                    p["last_action"] = "รอปิดจำลอง"
                return
            if crossed or loss_cut:
                p["pending"] = {"type": "exit", "due_ms": monotonic_ms + (ping_ms or 0),
                                 "reason": "ถึงขีดจำกัดขาดทุน" if loss_cut else "ถึงจุดหยุดหรือเป้าหมาย"}
                p["last_action"] = "ตั้งรอปิดจำลอง"
                return
            else:
                return
        pending = p.get("pending")
        if pending and pending["type"] == "entry":
            if proposal["signal"] != pending["side"] or ask - bid >= self.stop_distance or ping_ms is None:
                p["pending"] = None
                p["last_action"] = "ยกเลิกรายการรอ"
                return
            if monotonic_ms < pending["due_ms"]:
                p["last_action"] = "รอรายการจำลอง"
                return
            self._open(p, pending["side"], bid, ask, name)
            return
        if p["position"] or proposal["signal"] not in ("buy", "sell") or p["balance"] <= 0:
            p["last_action"] = "รอ"
            return
        if p["balance"] <= self.initial_balance * (1 - self.loss_cutoff):
            p["last_signal"] = "wait"
            p["last_action"] = "หยุดตามขีดจำกัดขาดทุน"
            return
        side = proposal["signal"]
        if ask - bid >= self.stop_distance:
            p["last_signal"] = "wait"
            p["last_action"] = "งดเข้าเพราะส่วนต่างราคา"
            return
        if ping_ms is None:
            p["last_signal"] = "wait"
            p["last_action"] = "งดเข้าเพราะไม่มีค่า ping"
            return
        p["pending"] = {"type": "entry", "side": side, "due_ms": monotonic_ms + ping_ms}
        p["last_action"] = "ตั้งรอเข้าจำลอง"

    def _open(self, p, side, bid, ask, name):
        entry = ask if side == "buy" else bid
        units = p["balance"] * self.risk_fraction / self.stop_distance
        stop, target = ((entry - self.stop_distance, entry + self.target_distance) if side == "buy"
                        else (entry + self.stop_distance, entry - self.target_distance))
        p["position"] = {"side": side, "entry": entry, "units": units, "stop": stop, "target": target}
        p["pending"] = None
        p["last_action"] = "เปิดสถานะจำลอง"
        self.log.append({"timestamp_ms": self.last_timestamp, "event": "entry", "portfolio": name, "side": side, "price": entry, "units": units})

    def _close(self, p, exit_price, name, reason):
        pos = p["position"]
        pnl = (exit_price - pos["entry"]) * pos["units"] * (1 if pos["side"] == "buy" else -1)
        p["balance"] += pnl
        p["pnl"] += pnl
        p["closed_trades"] += 1
        self.log.append({"timestamp_ms": self.last_timestamp, "event": "exit", "portfolio": name, "side": pos["side"], "price": exit_price, "pnl": pnl, "reason": reason + "; ปิดที่ราคาฝั่งที่สังเกตได้"})
        p["position"] = None
        p["pending"] = None
        p["last_signal"] = "wait"
        p["last_action"] = "ปิดสถานะจำลอง"

    def _view(self, p, bid, ask):
        pos = deepcopy(p["position"])
        unrealized = 0.0
        if pos:
            mark = bid if pos["side"] == "buy" else ask
            unrealized = (mark - pos["entry"]) * pos["units"] * (1 if pos["side"] == "buy" else -1)
        equity = p["balance"] + unrealized
        p["peak_equity"] = max(p["peak_equity"], equity)
        p["drawdown"] = max(p["drawdown"], (p["peak_equity"] - equity) / p["peak_equity"])
        return {"signal": p.get("last_signal", "wait"), "action": p.get("last_action", "รอ"), "balance": round(p["balance"], 6),
                "equity": round(equity, 6), "position": pos, "closed_trades": p["closed_trades"],
                "pnl": round(p["pnl"], 6), "drawdown": round(p["drawdown"], 6),
                "unrealized_pnl": round(unrealized, 6)}

    def _snapshot(self, proposals, central_reason):
        q = self.last_quote
        bots = []
        for name, p in self.bots.items():
            view = self._view(p, q["bid"], q["ask"])
            view.update(name=name, signal=proposals[name]["signal"], reason=proposals[name]["reason"])
            bots.append(view)
        central = self._view(self.central, q["bid"], q["ask"])
        central.update(name="central", reason=central_reason)
        return {**q, "status": "จำลอง", "notes": ["ค่าหน่วงจำลองเท่ากับ ping หนึ่งรอบไปกลับ ไม่ใช่ค่าความหน่วงขาเดียวหรือเวลาประมวลผลคำสั่ง", "ไม่รวมค่าคอมมิชชันและสวอป"],
                "bots": bots, "central": central, "log": list(self.log)}
