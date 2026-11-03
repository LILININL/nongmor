"""Guarded MT5 demo execution for explicit strategy plans."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import math
import re
import time
import uuid


class DemoBroker:
    MAGIC = 26110301
    FINAL_REJECTIONS = frozenset({10004, 10006, 10007, 10013, 10014, 10015, 10016, 10017, 10018, 10019, 10020, 10021, 10022, 10024, 10025, 10026, 10027, 10030})

    def __init__(self, mt5, expected_login, log_event, symbol="XAUUSD", expected_server=None):
        self.mt5 = mt5
        self.expected_login = expected_login
        self.log_event = log_event
        self.symbol = symbol
        self.expected_server = expected_server
        self._server_captured = expected_server is not None
        self.status = "พร้อมตรวจสอบบัญชี Demo ก่อนส่งคำสั่ง"
        self._blocked = False

    def _demo_account(self, *, require_permissions=True):
        terminal = self.mt5.terminal_info()
        account = self.mt5.account_info()
        if terminal is None or account is None:
            raise RuntimeError("อ่านสถานะ MT5 หรือบัญชีไม่ได้ ปฏิเสธการส่งคำสั่ง")
        if account.trade_mode != self.mt5.ACCOUNT_TRADE_MODE_DEMO or account.login != self.expected_login:
            self.status = "บัญชีไม่ใช่ Demo ที่อนุญาต ปฏิเสธคำสั่ง"
            raise RuntimeError(self.status)
        account_server = getattr(account, "server", None)
        if not self._server_captured:
            if not account_server:
                raise RuntimeError("บัญชีไม่มี server ที่ตรวจสอบได้ ปฏิเสธคำสั่ง")
            self.expected_server = account_server
            self._server_captured = True
        if account_server != self.expected_server:
            self.status = "บัญชีเชื่อมต่อกับ server ที่ไม่ได้รับอนุญาต"
            raise RuntimeError(self.status)
        if not getattr(terminal, "connected", False):
            raise RuntimeError("MT5 ไม่ได้เชื่อมต่อ")
        if require_permissions:
            if not getattr(terminal, "trade_allowed", False) or getattr(terminal, "tradeapi_disabled", True):
                raise RuntimeError("MT5 ไม่พร้อมสำหรับการส่งคำสั่ง Demo")
            if not getattr(account, "trade_allowed", False) or not getattr(account, "trade_expert", False):
                raise RuntimeError("บัญชี Demo ไม่อนุญาตการซื้อขายหรือ Expert Advisor")
        return account

    def _has_foreign_netting_position(self, account):
        if getattr(account, "margin_mode", None) == getattr(self.mt5, "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING", object()):
            return False
        positions = self.mt5.positions_get(symbol=self.symbol)
        if positions is None:
            raise RuntimeError("อ่าน position ไม่สำเร็จ ปฏิเสธคำสั่งในบัญชี netting")
        return any(getattr(position, "magic", None) != self.MAGIC for position in positions)

    def reconcile(self, *, operator_confirmed=False):
        if not operator_confirmed:
            raise RuntimeError("ปลดการระงับได้เมื่อผู้ควบคุมตรวจสอบสถานะบัญชีแล้วเท่านั้น")
        self._blocked = False
        self.status = "ปลดการระงับหลังผู้ควบคุมยืนยันแล้ว"

    def execute(self, plan):
        """Execute only allowlisted open/close/modify plans; never accepts SDK request dictionaries."""
        if self._blocked:
            self.status = "มีคำสั่ง Demo ที่ผลยังไม่ยืนยัน ต้องตรวจสอบก่อนส่งเพิ่ม"
            return {"status": "blocked", "reason": self.status}
        account = self._demo_account()
        if not isinstance(plan, dict) or plan.get("action") not in {"open", "close", "modify"}:
            raise ValueError("plan.action ต้องเป็น open, close หรือ modify")
        symbol = plan.get("symbol", self.symbol)
        if symbol != self.symbol:
            raise ValueError("symbol ใน plan ไม่ตรงกับ symbol ที่ feed ยืนยัน")
        info = self.mt5.symbol_info(self.symbol)
        tick = self.mt5.symbol_info_tick(self.symbol)
        if info is None or tick is None or getattr(info, "trade_mode", 0) == self.mt5.SYMBOL_TRADE_MODE_DISABLED:
            raise RuntimeError("symbol ไม่พร้อมซื้อขาย")
        point, tick_size = float(info.point), float(info.trade_tick_size)
        bid, ask = float(tick.bid), float(tick.ask)
        if any(not math.isfinite(v) or v <= 0 for v in (point, tick_size, bid, ask)) or ask < bid:
            raise RuntimeError("ข้อมูลราคา หรือ tick size ไม่ถูกต้อง")

        action = plan["action"]
        decision_id = str(plan.get("decision_id") or uuid.uuid4().hex)
        request_comment = "LAB-" + re.sub(r"[^A-Za-z0-9_-]", "", decision_id)[-20:]
        positions = None
        request = {"symbol": self.symbol, "magic": self.MAGIC, "comment": request_comment}
        if action == "open":
            side = str(plan.get("side", "")).lower()
            if side not in ("buy", "sell"):
                raise ValueError("open.side ต้องเป็น buy หรือ sell")
            volume = self._volume(plan.get("volume"), info)
            if self._has_foreign_netting_position(account):
                self.status = "บัญชี netting มี position ของแหล่งอื่น จึงไม่เปิดเพิ่ม"
                return {"status": "skipped", "reason": self.status}
            request.update(action=self.mt5.TRADE_ACTION_DEAL,
                           type=self.mt5.ORDER_TYPE_BUY if side == "buy" else self.mt5.ORDER_TYPE_SELL,
                           volume=volume, price=ask if side == "buy" else bid,
                           sl=self._optional_price(plan.get("sl"), tick_size),
                           tp=self._optional_price(plan.get("tp"), tick_size),
                           deviation=max(1, min(50, math.ceil((ask - bid) / point * 3))),
                           type_time=self.mt5.ORDER_TIME_GTC,
                           type_filling=self._filling(info))
        else:
            ticket = plan.get("ticket")
            if not isinstance(ticket, int) or isinstance(ticket, bool) or ticket <= 0:
                raise ValueError("close/modify.ticket ต้องเป็น ticket บวก")
            positions = self.mt5.positions_get(symbol=self.symbol)
            if positions is None:
                raise RuntimeError("อ่าน position ไม่สำเร็จ ปฏิเสธคำสั่ง")
            position = next((p for p in positions if p.ticket == ticket), None)
            if position is None or getattr(position, "magic", None) != self.MAGIC:
                self.status = "position ไม่ใช่ของ strategy นี้ จึงไม่แก้ไข"
                return {"status": "skipped", "reason": self.status}
            request["position"] = ticket
            if action == "close":
                close_volume = plan.get("volume")
                volume = self._volume(position.volume if close_volume is None else close_volume, info)
                if volume > float(position.volume):
                    raise ValueError("close.volume มากกว่า volume ของ position")
                buy_position = position.type == self.mt5.POSITION_TYPE_BUY
                request.update(action=self.mt5.TRADE_ACTION_DEAL,
                               type=self.mt5.ORDER_TYPE_SELL if buy_position else self.mt5.ORDER_TYPE_BUY,
                               volume=volume, price=bid if buy_position else ask,
                               deviation=max(1, min(50, math.ceil((ask - bid) / point * 3))),
                               type_time=self.mt5.ORDER_TIME_GTC,
                               type_filling=self._filling(info))
            else:
                sl, tp = plan.get("sl"), plan.get("tp")
                if sl is None and tp is None:
                    raise ValueError("modify ต้องระบุ sl หรือ tp")
                request.update(action=self.mt5.TRADE_ACTION_SLTP,
                               sl=self._optional_price(position.sl if sl is None else sl, tick_size),
                               tp=self._optional_price(position.tp if tp is None else tp, tick_size))

        account = self._demo_account()
        if action == "open" and self._has_foreign_netting_position(account):
            return {"status": "skipped", "reason": "บัญชี netting มี position ของแหล่งอื่น จึงไม่เปิดเพิ่ม"}
        checked = self.mt5.order_check(request)
        if checked is None or checked.retcode != 0:
            self.status = "MT5 ปฏิเสธการตรวจสอบคำสั่งก่อนส่ง"
            return {"status": "rejected", "reason": self.status, "retcode": getattr(checked, "retcode", None)}
        account = self._demo_account()
        if action == "open" and self._has_foreign_netting_position(account):
            return {"status": "skipped", "reason": "บัญชี netting มี position ของแหล่งอื่น จึงไม่เปิดเพิ่ม"}
        intent = {"decision_id": decision_id[:100], "strategy": str(plan.get("strategy", ""))[:80],
                  "action": action, "symbol": self.symbol, "request": dict(request)}
        self.log_event("demo_order_intent", intent)
        started = time.perf_counter_ns()
        try:
            result = self.mt5.order_send(request)
        except Exception:
            result = None
        elapsed = round((time.perf_counter_ns() - started) / 1_000_000, 3)
        if result is None:
            self._blocked = True
            status, retcode = "unknown", None
        else:
            retcode = int(result.retcode)
            status = "done" if retcode in (self.mt5.TRADE_RETCODE_DONE, self.mt5.TRADE_RETCODE_DONE_PARTIAL) else "rejected" if retcode in self.FINAL_REJECTIONS else "unknown"
            self._blocked = status == "unknown"
        outcome = {"decision_id": intent["decision_id"], "status": status, "retcode": retcode,
                   "order": getattr(result, "order", None), "deal": getattr(result, "deal", None),
                   "requested_volume": request.get("volume"), "fill_volume": getattr(result, "volume", None) if result else None,
                   "fill_price": getattr(result, "price", None) if result else None,
                   "broker_comment": re.sub(r"[^A-Za-z0-9 _.-]", "", str(getattr(result, "comment", "")))[:80] if result else "",
                   "external_retcode": getattr(result, "retcode_external", None) if result else None,
                   "elapsed_ms": elapsed}
        self.log_event("demo_order_result", outcome)
        self.status = "คำสั่งสำเร็จ" if status == "done" else "คำสั่งถูกปฏิเสธ" if status == "rejected" else "ผลคำสั่งไม่ยืนยัน ต้องตรวจสอบก่อนส่งเพิ่ม"
        return {"status": status, "reason": self.status, "intent": intent, "result": outcome}

    @staticmethod
    def _volume(value, info):
        if isinstance(value, bool):
            raise ValueError("volume ต้องเป็นจำนวน lot ที่ถูกต้อง")
        try:
            volume = Decimal(str(value))
            minimum, step, maximum = map(Decimal, map(str, (info.volume_min, info.volume_step, info.volume_max)))
            valid = (all(v.is_finite() for v in (volume, minimum, step, maximum)) and minimum > 0 and
                     step > 0 and maximum >= minimum and minimum <= volume <= maximum and (volume - minimum) % step == 0)
        except Exception as exc:
            raise ValueError("volume ต้องเป็นจำนวน lot ที่ถูกต้อง") from exc
        if not valid:
            raise ValueError("volume ไม่ตรงกับ min/max/step ของ broker")
        return float(volume)

    @staticmethod
    def _optional_price(value, tick_size):
        if value is None:
            return 0.0
        try:
            price = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("SL/TP ต้องเป็นราคา หรือ None") from exc
        if not math.isfinite(price) or price < 0:
            raise ValueError("SL/TP ต้องเป็นราคาบวก หรือ 0 เพื่อลบ")
        return float((Decimal(str(price)) / Decimal(str(tick_size))).to_integral_value(rounding=ROUND_HALF_UP) * Decimal(str(tick_size))) if price else 0.0

    def _filling(self, info):
        # MQL symbol flags are 1/2; Python 5.0.6231 exports only the distinct order enums.
        if int(info.filling_mode) & 1:
            return self.mt5.ORDER_FILLING_FOK
        if int(info.filling_mode) & 2:
            return self.mt5.ORDER_FILLING_IOC
        raise RuntimeError("symbol ไม่มีนโยบาย FOK หรือ IOC ที่รองรับ")
