"""Thai console view for the MT5 account and Demo/paper decisions."""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone, timedelta

_ANSI = False
_ACTIVE_STREAM = None
_GREEN, _YELLOW, _RESET = "\x1b[32m", "\x1b[33m", "\x1b[0m"
_BLUE, _RED, _CYAN, _DIM = "\x1b[94m", "\x1b[91m", "\x1b[96m", "\x1b[90m"
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_THAI_TZ = timezone(timedelta(hours=7))
_ORDER_TYPES = {2: "Buy Limit", 3: "Sell Limit", 4: "Buy Stop", 5: "Sell Stop", 6: "Buy Stop Limit", 7: "Sell Stop Limit"}


def enable_ansi(stream=None) -> bool:
    """Enable color only on an interactive console; return whether it is enabled."""
    global _ANSI
    stream = stream or sys.stdout
    _ANSI = bool(getattr(stream, "isatty", lambda: False)())
    if _ANSI and os.name == "nt":
        try:
            kernel = ctypes.windll.kernel32
            kernel.GetStdHandle.restype = ctypes.c_void_p
            kernel.GetStdHandle.argtypes = [ctypes.c_ulong]
            kernel.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
            kernel.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            handle, mode = kernel.GetStdHandle(ctypes.c_ulong(-11).value), ctypes.c_uint()
            _ANSI = bool(kernel.GetConsoleMode(handle, ctypes.byref(mode))) and bool(kernel.SetConsoleMode(handle, mode.value | 5))
        except (AttributeError, OSError):
            _ANSI = False
    return _ANSI


def _paint(text, color):
    return f"{color}{text}{_RESET}" if _ANSI else str(text)


def _pnl(value, suffix=""):
    color = _BLUE if isinstance(value, (int, float)) and value > 0 else _RED if isinstance(value, (int, float)) and value < 0 else _DIM
    return _paint(_num(value) + suffix, color)


def _num(value, digits=2):
    return "—" if value is None else f"{value:,.{digits}f}" if isinstance(value, (int, float)) else str(value)


def _when(ms, tz):
    if ms is None:
        return "—"
    try:
        return datetime.fromtimestamp(float(ms) / 1000, tz).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError, OSError, OverflowError):
        return "—"


def _side(value):
    return "ซื้อ" if value in (0, "0", "buy", "BUY") else "ขาย" if value in (1, "1", "sell", "SELL") else str(value) if value is not None else "—"


def _display(value):
    if value is None:
        return "—"
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")) if isinstance(value, (dict, list)) else str(value)


def _order_summary(order):
    if not order:
        return "—"
    result = order.get("result") if isinstance(order.get("result"), dict) else {}
    vals = [f"สถานะ {order.get('status', '—')}"]
    ticket = result.get("order") or result.get("deal") or result.get("ticket") or order.get("ticket")
    if ticket is not None:
        vals.append(f"ตั๋ว {ticket}")
    volume = result.get("fill_volume", result.get("volume", order.get("volume")))
    if volume is not None:
        vals.append(f"ปริมาณ {_num(volume,4)}")
    price = result.get("price", result.get("fill_price", order.get("fill_price")))
    if price is not None:
        vals.append(f"ราคาจับคู่ {_num(price,4)}")
    elapsed = result.get("elapsed_ms", order.get("elapsed_ms"))
    if elapsed is not None:
        vals.append(f"เวลา {_num(elapsed)} ms")
    return " | ".join(vals)


def format_screen(snapshot, bot_state=None, status="", elapsed_seconds=0) -> str:
    """Format one snapshot without I/O or side effects."""
    snapshot = snapshot or {}
    bot_state = bot_state or {}
    demo = bot_state.get("mode") == "demo"
    connected = bool(snapshot.get("connected"))
    title = "● MT5 เชื่อมต่อ" if connected else "● MT5 ยังไม่เชื่อมต่อ"
    if _ANSI:
        title = f"{_GREEN if connected else _YELLOW}{title}{_RESET}"
    age = snapshot.get("quote_age_seconds")
    status = status or (f"ราคาอายุ {_num(age)} วินาที" if age is not None else snapshot.get("status", ""))
    out = [title + (f" • {status}" if status else ""), "━━ บัญชีจาก MT5 ━━"]
    account = snapshot.get("account") or {}
    if not snapshot.get("account"):
        out.append("รอข้อมูลบัญชี…")
    else:
        cur = account.get("currency") or ""
        cash = lambda key: _pnl(account.get(key), f" {cur}".rstrip()) if key == "profit" else f"{_num(account.get(key))} {cur}".rstrip()
        out.extend([f"บัญชี {account.get('login_masked') or '—'} | {account.get('server') or '—'}",
                    _paint(f"ยอด {cash('balance')} | Equity {cash('equity')}", "\x1b[1;97m") + f" | ลอยตัว {cash('profit')}",
                    f"Margin {cash('margin')} | คงเหลือ {cash('margin_free')} | ระดับ {_num(account.get('margin_level'))}%",
                    f"เครดิต {cash('credit')} | Leverage {account.get('leverage') or '—'} | โหมด { {0: 'เดโม', 1: 'แข่งขัน', 2: 'เงินจริง'}.get(account.get('trade_mode'), 'ไม่ทราบ')}"])
    digits = snapshot.get("digits") if isinstance(snapshot.get("digits"), int) else 2
    last = snapshot.get("last")
    out.extend(["━━ ราคา / ฟีด ━━", f"{snapshot.get('symbol') or '—'} | Bid {_num(snapshot.get('bid'),digits)} / Ask {_num(snapshot.get('ask'),digits)} | Last {'ไม่มี Last' if last == 0 else _num(last,digits)}",
                f"Spread {_num(snapshot.get('spread_price'),digits)} / {_num(snapshot.get('spread_points'))} จุด | Ping ไป-กลับ {_num(snapshot.get('ping_ms'))} ms | IPC {_num(snapshot.get('read_ms'))} ms",
                f"เวลาเครื่องรับ (UTC+7): {_when(snapshot.get('received_timestamp_ms'), _THAI_TZ)}",
                f"เวลาฟีดดิบ (ไม่ปรับโซน): {_when(snapshot.get('broker_timestamp_ms'), timezone.utc)}"])
    positions = snapshot.get("positions")
    out.append(f"━━ สถานะเปิด: {len(positions)} ━━" if positions is not None else "━━ สถานะเปิด ━━")
    if positions is None and not connected:
        out.append("ยังอ่านรายการไม่ได้")
    elif not positions:
        out.append("ไม่มีสถานะเปิด")
    else:
        for p in positions:
            price_digits = p.get("digits", digits)
            opening = _paint(f"#{p.get('ticket','—')} {p.get('symbol','—')} {_side(p.get('type'))} {_num(p.get('volume'),4)} lots", _GREEN)
            out.append(f"{opening} | เปิด {_num(p.get('price_open'),price_digits)} ปัจจุบัน {_num(p.get('price_current'),price_digits)} | P/L {_pnl(p.get('profit'))} Swap {_num(p.get('swap'))}")
            out.append(f"  SL {_num(p.get('sl'),price_digits)} TP {_num(p.get('tp'),price_digits)} | เวลาฟีด {_when(p.get('time_msc'),timezone.utc)} | {p.get('comment') or '—'}")
    orders = snapshot.get("orders")
    out.append(f"━━ คำสั่งรอดำเนินการ: {len(orders)} ━━" if orders is not None else "━━ คำสั่งรอดำเนินการ ━━")
    if orders is None and not connected:
        out.append("ยังอ่านรายการไม่ได้")
    elif not orders:
        out.append("ไม่มีคำสั่งรอดำเนินการ")
    else:
        for o in orders:
            typ = _ORDER_TYPES.get(o.get("type"), str(o.get("type", "—")))
            price_digits = o.get("digits", digits)
            out.append(f"#{o.get('ticket','—')} เวลาฟีด {_when(o.get('time_setup_msc'),timezone.utc)} {typ} {o.get('symbol','—')} {_num(o.get('volume_current'),4)}/{_num(o.get('volume_initial'),4)} lots | เข้า {_num(o.get('price_open'),price_digits)} ปัจจุบัน {_num(o.get('price_current'),price_digits)} SL {_num(o.get('sl'),price_digits)} TP {_num(o.get('tp'),price_digits)} StopLimit {_num(o.get('price_stoplimit'),price_digits)} | {o.get('comment') or '—'}")
    out.append("━━ DEMO: เปิดใช้การเทรดอัตโนมัติ ━━" if demo else "━━ บอทกฎคำนวณ (จำลองเท่านั้น) ━━")
    if demo:
        phase = bot_state.get("phase", "waiting") if connected else "disconnected"
        phases = {"analyzing": "AI กำลังทำงาน", "waiting": "รอรอบถัดไป", "waiting_data": "รอราคาสด",
                  "stale_feed": "รอราคาอัปเดต", "paused": "ยังไม่อนุญาตเทรด", "blocked": "ต้องตรวจผลคำสั่งค้าง",
                  "retry": "AI ติดขัด รอลองใหม่", "disconnected": "ยังไม่ทำงาน — MT5 ยังไม่เชื่อมต่อ"}
        color = _RED if phase in ("blocked", "retry", "disconnected") else _YELLOW if phase in ("paused", "stale_feed", "waiting_data") else _CYAN if phase == "analyzing" else _GREEN
        dots = (".   ", "..  ", "... ", "....")[int(elapsed_seconds) % 4]
        timer = f" {_num(bot_state.get('phase_age_seconds'),0)}s" if phase == "analyzing" else f" อีก {_num(bot_state.get('next_review_seconds'),0)}s" if phase in ("waiting", "retry") else ""
        out.append(_paint(f"บอท {dots} {phases.get(phase, 'รอสถานะ')}{timer}", "\x1b[1m" + color))
        out.append(f"รอบ {bot_state.get('round_count',0)} | ตอบกลับ {bot_state.get('response_count',0)} | คำตอบล่าสุด {_when(bot_state.get('last_reply_ms'), _THAI_TZ)}")
        if "algo_trading" in bot_state:
            algo = "เปิด" if connected and bot_state["algo_trading"] else "ปิด" if connected else "ยังตรวจไม่ได้"
            out.append(_paint(f"Algo Trading: {algo}", _GREEN if connected and bot_state["algo_trading"] else _YELLOW))
        agent_names = {"market structure analyst":"ตลาด", "risk and execution reviewer":"คำสั่ง", "independent strategy researcher":"แนวคิด", "risk_manager":"ความเสี่ยง"}
        actions = {"open":"เปิด", "close":"ปิด", "modify":"ปรับ", "wait":"รอ"}
        agents = []
        for agent in bot_state.get("agents") or []:
            name = agent_names.get(agent.get("name"), agent.get("name", "Agent"))
            agents.append(f"{name}: {actions.get(agent.get('action'), 'รอ')}")
        if agents:
            out.append(_paint("เอเจนต์ | " + " | ".join(agents), _DIM))
        order = bot_state.get('last_order')
        order_color = _GREEN if order and order.get('status') in ('done', 'filled') else _YELLOW
        out.append("คำสั่งล่าสุด: " + _paint(_order_summary(order), order_color))
        out.append(f"P/L สุทธิ: {_pnl(bot_state.get('net_pnl'))} | ดีล: {_display(bot_state.get('deals'))}")
        error = bot_state.get("last_error") or bot_state.get("error")
        if error:
            out.append(_paint(f"ข้อผิดพลาด: {str(error)[:160]}", _RED))
    elif not bot_state:
        out.append("รอข้อมูลบอท…")
    else:
        names, signals = {"trend":"ตามแนวโน้ม", "breakout":"เบรกเอาต์", "mean_reversion":"กลับสู่ค่าเฉลี่ย"}, {"buy":"ซื้อ", "sell":"ขาย", "wait":"รอ"}
        for bot in (bot_state.get("bots") or [])[:3]:
            pos = bot.get("position")
            if isinstance(pos, dict):
                pos = f"{_side(pos.get('side'))} {_num(pos.get('units'))} หน่วย @ {_num(pos.get('entry'))}"
            out.append(f"{names.get(bot.get('name'),bot.get('name','บอท'))}: {signals.get(bot.get('signal'),bot.get('signal','—'))} | {bot.get('action') or 'รอประเมิน'} | Equity {_num(bot.get('equity'))} | {pos or 'ว่าง'}")
        c = bot_state.get("central")
        if c:
            out.append(f"ผลรวม: {signals.get(c.get('signal'),c.get('signal','—'))} | Equity {_num(c.get('equity'))}")
        for item in (bot_state.get("pending") or bot_state.get("pending_entries") or bot_state.get("pending_exits") or [])[:3]:
            out.append(f"รายการรอ: {item.get('event','—')} • {item.get('reason','—')}")
    if elapsed_seconds:
        out.append(f"ทำงานมา {_num(elapsed_seconds,0)} วินาที")
    out.append("Ctrl+C หยุดบอท | สถานะที่เปิดยังอยู่ใน MT5" if demo else "บัญชีและสถานะเปิดมาจาก MT5 | Ctrl+C หยุดบอท")
    out = [_paint(line, _GREEN if line.startswith("━━ สถานะเปิด") else _YELLOW if line.startswith("━━ คำสั่งรอ") else _CYAN) if line.startswith("━━") else _paint(line, _DIM) if line.startswith(("เวลาเครื่อง", "เวลาฟีดดิบ")) else line for line in out]
    return "\n".join(out)


def _cell_width(char):
    if unicodedata.combining(char) or unicodedata.category(char).startswith("M"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def _wrap_line(text, width):
    lines, line, cells, style = [], "", 0, ""
    for token in re.findall(r"\x1b\[[0-9;]*m|[^\x00-\x1f\x7f]", text):
        if _SGR.fullmatch(token):
            line += token
            style = "" if token == _RESET else style + token
            continue
        size = _cell_width(token)
        if cells + size > width:
            lines.append(line + (_RESET if style else ""))
            line, cells = style, 0
        line += token
        cells += size
    lines.append(line + (_RESET if style else ""))
    return lines


def _viewport(text, columns, rows, now):
    width, height = max(1, columns - 1), max(1, rows - 1)
    lines = [part for line in text.splitlines() for part in _wrap_line(line, width)]
    if len(lines) <= height:
        return lines
    if height < 6:
        return lines[:height]
    head = min(9, max(1, (height - 2) // 3))
    foot = min(9, height - head - 2)
    room = height - head - foot - 1
    body = lines[head:-foot]
    count = (len(body) + room - 1) // room
    page = int(now // 8) % count
    marker = _paint(f"รายการหน้า {page+1}/{count} • สลับอัตโนมัติ", _YELLOW)
    marker = _wrap_line(marker, width)[0]
    return lines[:head] + [marker] + body[page*room:(page+1)*room] + lines[-foot:]


def end_screen():
    global _ACTIVE_STREAM
    if _ACTIVE_STREAM is not None:
        _ACTIVE_STREAM.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        _ACTIVE_STREAM.flush()
        _ACTIVE_STREAM = None


def emit_screen(text, stream=None):
    """Fit every frame into the viewport; never write into terminal scrollback."""
    global _ACTIVE_STREAM
    stream = stream or sys.stdout
    tty = getattr(stream, "isatty", lambda: False)()
    if _ANSI and tty:
        if _ACTIVE_STREAM is not stream:
            end_screen()
            stream.write("\x1b[?1049h\x1b[?25l\x1b[2J")
            _ACTIVE_STREAM = stream
        try:
            size = os.get_terminal_size(stream.fileno())
        except (OSError, AttributeError, ValueError):
            size = os.terminal_size((120, 32))
        lines = _viewport(text, size.columns, size.lines, time.monotonic())
        stream.write("\x1b[H" + "\n".join(line + "\x1b[K" for line in lines) + "\x1b[J")
    else:
        stream.write(text + "\n")
    stream.flush()
