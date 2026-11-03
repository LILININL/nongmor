"""Read-only sampled quote access to an already-running MetaTrader 5 terminal."""

from __future__ import annotations

import importlib
import math
import subprocess
import time
from pathlib import Path


class LiveFeed:
    def __init__(self, symbol="XAUUSD", terminal_path="C:/Program Files/HFM Metatrader 5/terminal64.exe", *, mt5=None, process_paths=None):
        self.symbol = symbol
        self.terminal_path = Path(terminal_path)
        self._mt5 = mt5
        self._process_paths = process_paths
        self._connected = False
        self._last_time_msc = None
        self.last_status = "ยังไม่ได้เชื่อมต่อ MT5"
        self.ping_ms = None

    @staticmethod
    def _running_terminal_paths():
        script = "(Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\").ExecutablePath"
        try:
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=5, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError("ตรวจสอบโปรเซส MT5 ไม่สำเร็จ") from exc
        return [Path(line.strip()) for line in result.stdout.splitlines() if line.strip()]

    def connect(self):
        paths = self._process_paths() if callable(self._process_paths) else self._process_paths
        if paths is None:
            paths = self._running_terminal_paths()
        target = str(self.terminal_path.resolve()).casefold()
        if not any(str(Path(path).resolve()).casefold() == target for path in paths):
            raise RuntimeError(f"ไม่พบ MT5 ที่กำลังทำงานจากไฟล์ที่ระบุ: {self.terminal_path}")
        if self._mt5 is None:
            try:
                self._mt5 = importlib.import_module("MetaTrader5")
            except ImportError as exc:
                raise RuntimeError("ยังไม่ได้ติดตั้งแพ็กเกจ MetaTrader5 ใน Python environment นี้") from exc
        if not self._mt5.initialize(str(self.terminal_path), timeout=5000):
            raise RuntimeError("เชื่อมต่อ MT5 ไม่สำเร็จ")
        self._connected = True
        terminal = self._mt5.terminal_info()
        if terminal is None or not getattr(terminal, "connected", False):
            self.close()
            raise RuntimeError("MT5 ยังไม่ได้เชื่อมต่อกับเซิร์ฟเวอร์")

        info = self._mt5.symbol_info(self.symbol)
        if info is None or getattr(info, "trade_mode", 0) == 0:
            symbols = self._mt5.symbols_get()
            candidates = [s.name for s in (symbols or ()) if s.name.upper().startswith(self.symbol.upper()) and getattr(s, "trade_mode", 0) != 0]
            if len(candidates) == 1:
                self.symbol = candidates[0]
                info = self._mt5.symbol_info(self.symbol)
            else:
                self.close()
                listed = ", ".join(candidates) if candidates else "ไม่พบ"
                raise RuntimeError(f"หา symbol ทองที่ซื้อขายได้อย่างชัดเจนไม่สำเร็จ; ตัวเลือก: {listed}")
        self._last_time_msc = None
        self.last_status = "เชื่อมต่อแล้ว รอให้ฟีดอัปเดตก่อนเริ่มประเมิน"
        return {"symbol": self.symbol, "digits": getattr(info, "digits", None), "point": getattr(info, "point", None), "source": "MT5 sampled quotes"}

    def next_quote(self):
        if not self._connected:
            raise RuntimeError("ต้องเรียก connect() ก่อน")
        started = time.perf_counter_ns()
        terminal = self._mt5.terminal_info()
        if terminal is None or not getattr(terminal, "connected", False):
            raise RuntimeError("MT5 ขาดการเชื่อมต่อกับเซิร์ฟเวอร์ กำลังรอเชื่อมใหม่")
        ping_us = getattr(terminal, "ping_last", None)
        self.ping_ms = (float(ping_us) / 1000 if isinstance(ping_us, (int, float))
                        and not isinstance(ping_us, bool) and math.isfinite(ping_us) and ping_us > 0 else None)
        tick = self._mt5.symbol_info_tick(self.symbol)
        read_ms = (time.perf_counter_ns() - started) / 1_000_000
        received_ms = int(time.time() * 1000)
        monotonic_ms = time.monotonic_ns() // 1_000_000
        if tick is None:
            self.last_status = f"ยังไม่มีราคา {self.symbol} ให้เปิดกราฟทองใน MT5"
            return None
        bid, ask = float(tick.bid), float(tick.ask)
        tick_ms = int(getattr(tick, "time_msc", 0) or int(tick.time) * 1000)
        if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
            self.last_status = "ราคาจาก MT5 ไม่ถูกต้อง ยังไม่เริ่มประเมิน"
            return None
        if tick_ms <= 0:
            self.last_status = "เวลาราคาจาก MT5 ไม่ถูกต้อง"
            return None
        if self._last_time_msc is None:
            self._last_time_msc = tick_ms
            self.last_status = "ได้รับราคาตั้งต้นแล้ว กำลังรออัปเดตเพื่อยืนยันว่าฟีดเดินอยู่"
            return None
        if tick_ms < self._last_time_msc:
            raise RuntimeError("นาฬิกาฟีดถอยหลัง กำลังเชื่อมใหม่และรอยืนยันราคาอัปเดต")
        if tick_ms == self._last_time_msc:
            self.last_status = "เชื่อมต่ออยู่ แต่ยังไม่มีราคาชุดใหม่"
            return None
        self._last_time_msc = tick_ms
        self.last_status = "รับราคาอัปเดตแล้ว"
        # Server clock is kept opaque; local receipt time and monotonic time serve different purposes.
        return {"timestamp_ms": received_ms, "broker_timestamp_ms": tick_ms,
                "monotonic_ms": monotonic_ms, "ping_ms": self.ping_ms, "read_ms": round(read_ms, 3),
                "bid": bid, "ask": ask, "source": "MT5 sampled quotes", "symbol": self.symbol}

    @staticmethod
    def _fields(item, names):
        return {name: getattr(item, name, None) for name in names}

    def trade_snapshot(self):
        """Read current terminal/account/trade-tab state without changing it."""
        if not self._connected:
            raise RuntimeError("ต้องเรียก connect() ก่อน")
        started = time.perf_counter_ns()
        terminal = self._mt5.terminal_info()
        if terminal is None or not getattr(terminal, "connected", False):
            self.last_status = "MT5 ขาดการเชื่อมต่อกับเซิร์ฟเวอร์"
            raise RuntimeError(self.last_status)
        account = self._mt5.account_info()
        if account is None:
            raise RuntimeError("อ่านข้อมูลบัญชีจาก MT5 ไม่สำเร็จ")
        positions = self._mt5.positions_get()
        if positions is None:
            raise RuntimeError("อ่านสถานะ position จาก MT5 ไม่สำเร็จ")
        orders = self._mt5.orders_get()
        if orders is None:
            raise RuntimeError("อ่านรายการ pending order จาก MT5 ไม่สำเร็จ")
        info = self._mt5.symbol_info(self.symbol)
        tick = self._mt5.symbol_info_tick(self.symbol)
        if info is None or tick is None:
            raise RuntimeError(f"อ่านข้อมูลราคา {self.symbol} จาก MT5 ไม่สำเร็จ")

        ping_us = getattr(terminal, "ping_last", None)
        ping_ms = (float(ping_us) / 1000 if isinstance(ping_us, (int, float))
                   and not isinstance(ping_us, bool) and math.isfinite(ping_us) and ping_us > 0 else None)
        login = str(getattr(account, "login", ""))
        account_data = self._fields(account, (
            "currency", "balance", "credit", "equity", "profit", "margin", "margin_free",
            "margin_level", "leverage", "trade_mode", "server",
        ))
        account_data["login_masked"] = f"••••{login[-4:]}" if login else None
        position_fields = ("ticket", "time_msc", "type", "symbol", "volume", "price_open", "sl", "tp", "price_current", "swap", "profit", "comment")
        order_fields = ("ticket", "time_setup_msc", "type", "symbol", "volume_initial", "volume_current", "price_open", "sl", "tp", "price_current", "price_stoplimit", "comment")
        bid, ask = float(tick.bid), float(tick.ask)
        if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
            raise RuntimeError("ราคาจาก MT5 ไม่ถูกต้อง")
        point = getattr(info, "point", None)
        symbol_digits = {self.symbol: getattr(info, "digits", 8)}
        for name in {row.symbol for row in (*positions, *orders)} - {self.symbol}:
            detail = self._mt5.symbol_info(name)
            symbol_digits[name] = getattr(detail, "digits", 8)
        read_ms = (time.perf_counter_ns() - started) / 1_000_000
        self.ping_ms = ping_ms
        self.last_status = "อ่านข้อมูลบัญชีและรายการซื้อขายแล้ว"
        return {
            "connected": True, "symbol": self.symbol, "digits": getattr(info, "digits", None), "point": point,
            "bid": bid, "ask": ask, "last": float(getattr(tick, "last", 0) or 0),
            "spread_price": ask - bid,
            "spread_points": (ask - bid) / point if isinstance(point, (int, float)) and point > 0 else None,
            "ping_ms": ping_ms,
            "broker_timestamp_ms": int(getattr(tick, "time_msc", 0) or int(tick.time) * 1000),
            "received_timestamp_ms": int(time.time() * 1000), "account": account_data,
            "positions": [{**self._fields(row, position_fields), "digits": symbol_digits[row.symbol]} for row in positions],
            "orders": [{**self._fields(row, order_fields), "digits": symbol_digits[row.symbol]} for row in orders], "read_ms": round(read_ms, 3),
        }

    def close(self):
        if self._connected:
            self._mt5.shutdown()
            self._connected = False
