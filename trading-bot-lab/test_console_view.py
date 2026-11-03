import unittest
import io
import os
from unittest.mock import patch

import console_view


class ConsoleViewTests(unittest.TestCase):
    def test_waiting_state_has_no_fake_account_or_object_repr(self):
        text = console_view.format_screen(None)
        self.assertIn("รอข้อมูลบัญชี", text)
        self.assertIn("รอข้อมูลบอท", text)
        self.assertIn("ยังอ่านรายการไม่ได้", text)
        self.assertNotIn("[object Object]", text)

    def test_real_zero_values_and_missing_values_are_distinct(self):
        text = console_view.format_screen({"connected": True, "last": 0, "account": {
            "currency": "USD", "balance": 0, "equity": 0, "profit": 0,
            "margin": None, "margin_free": 0, "login_masked": "***42"}})
        self.assertIn("ยอด 0.00 USD", text)
        self.assertIn("ไม่มี Last", text)
        self.assertIn("Margin — USD", text)
        self.assertIn("บัญชี ***42", text)

    def test_clock_labels_keep_broker_and_receipt_timestamps_separate(self):
        text = console_view.format_screen({"broker_timestamp_ms": 0, "received_timestamp_ms": 1000})
        self.assertIn("เวลาเครื่องรับ (UTC+7): 1970-01-01 07:00:01", text)
        self.assertIn("เวลาฟีดดิบ (ไม่ปรับโซน): 1970-01-01 00:00:00", text)

    def test_connected_header_is_green_when_color_is_enabled(self):
        with patch.object(console_view, "_ANSI", True):
            text = console_view.format_screen({"connected": True})
        self.assertIn("\x1b[32m● MT5 เชื่อมต่อ\x1b[0m", text)

    def test_positions_render_fields_without_object_repr(self):
        text = console_view.format_screen({}, {"bots": [{"name": "trend", "signal": "buy",
            "equity": 1005, "position": {"side": "buy", "entry": 2200, "units": 2}}]})
        self.assertIn("ตามแนวโน้ม: ซื้อ |", text)
        self.assertIn("ซื้อ 2.00 หน่วย @ 2,200.00", text)
        self.assertNotIn("'side':", text)

    def test_trade_rows_include_tab_fields_and_connected_empty_lists(self):
        s = {"connected": True, "positions": [{"ticket": 12, "time_msc": 1000, "type": 0,
             "symbol": "XAUUSD", "volume": 0.1, "price_open": 2200, "price_current": 2201,
             "sl": 2190, "tp": 2220, "swap": -0.2, "profit": 1.0, "comment": "rule"}],
             "orders": [{"ticket": 13, "time_setup_msc": 1000, "type": 2, "symbol": "XAUUSD",
             "volume_initial": 0.2, "volume_current": 0.1, "price_open": 2190, "sl": 2180,
             "tp": 2200, "price_current": 2195, "price_stoplimit": 2189, "comment": "wait"}]}
        text = console_view.format_screen(s)
        for value in ("#12", "XAUUSD", "Swap -0.20", "2,190.00", "rule", "Buy Limit", "0.1000/0.2000", "StopLimit 2,189.00"):
            self.assertIn(value, text)
        empty = console_view.format_screen({"connected": True, "positions": [], "orders": []})
        self.assertIn("ไม่มีสถานะเปิด", empty)
        self.assertIn("ไม่มีคำสั่งรอดำเนินการ", empty)

    def test_compact_header_and_footer(self):
        text = console_view.format_screen({"account": {"balance": 0, "equity": 0, "profit": 0,
            "margin": 0, "margin_free": 0, "margin_level": 0, "credit": 0}}, status="ราคาใหม่ 3 ชุด")
        self.assertIn("ราคาใหม่ 3 ชุด", text)
        self.assertIn("บัญชีและสถานะเปิดมาจาก MT5 | Ctrl+C หยุดบอท", text)
        self.assertLessEqual(len(text.splitlines()), 24)

    def test_demo_mode_shows_agents_and_never_claims_activity_when_disconnected(self):
        text = console_view.format_screen({"connected": False, "positions": [], "orders": []}, {
            "mode": "demo", "status": "รอ MT5", "agents": [{"name": "ทอง", "strategy": "trend",
            "action": "รอ", "reason": "feed stale", "confidence": 0.7, "version": "v1"}],
            "last_order": None, "net_pnl": 0, "deals": []})
        self.assertIn("DEMO: เปิดใช้การเทรดอัตโนมัติ", text)
        self.assertIn("ยังไม่ทำงาน — MT5 ยังไม่เชื่อมต่อ", text)
        self.assertIn("ทอง: รอ", text)
        self.assertNotIn("กลยุทธ์ trend", text)
        self.assertNotIn("ความเชื่อมั่น", text)
        self.assertNotIn("feed stale", text)
        self.assertIn("Ctrl+C หยุดบอท", text)
        self.assertNotIn("บัญชีจาก MT5 (อ่านอย่างเดียว)", text)

    def test_connected_demo_displays_status_error_and_actual_positions(self):
        text = console_view.format_screen({"connected": True, "positions": [{"ticket": 88,
            "type": 1, "symbol": "XAUUSD", "volume": 0.1, "price_open": 2200}], "orders": []}, {
            "mode": "demo", "phase": "analyzing", "agents": [], "error": "order rejected",
            "last_order": {"status": "filled", "reason": "sent", "intent": "buy", "elapsed_ms": 123,
                "result": {"order": 88, "deal": 99, "volume": 0.1, "price": 2210,
                           "request": {"symbol": "XAUUSD", "secret": "omit"}}}, "net_pnl": -2, "deals": 1})
        self.assertIn("AI กำลังทำงาน", text)
        self.assertIn("#88", text)
        self.assertIn("คำสั่งล่าสุด: สถานะ filled | ตั๋ว 88 | ปริมาณ 0.1000 | ราคาจับคู่ 2,210.0000 | เวลา 123.00 ms", text)
        self.assertNotIn("secret", text)
        self.assertIn("ข้อผิดพลาด: order rejected", text)
        self.assertIn("สถานะที่เปิดยังอยู่ใน MT5", text)

    def test_agent_system_roles_use_friendly_names(self):
        text = console_view.format_screen({"connected": True}, {"mode": "demo", "agents": [
            {"name": "risk_manager", "strategy": "risk rules", "action": "review", "confidence": 0.2}]})
        self.assertIn("ความเสี่ยง: รอ", text)
        self.assertNotIn("ความเชื่อมั่นโมเดล", text)

    def test_algo_status_and_startup_result_remain_visible(self):
        state = {"mode": "demo", "algo_trading": True,
                 "startup": {"reason": "เปิด Algo Trading อัตโนมัติสำเร็จ"}}
        text = console_view.format_screen({"connected": True}, state)
        self.assertIn("Algo Trading: เปิด", text)
        self.assertNotIn("เริ่มโปรแกรม:", text)
        disconnected = console_view.format_screen(None, state)
        self.assertIn("Algo Trading: ยังตรวจไม่ได้", disconnected)

    def test_demo_mode_zero_and_non_gold_price_precision_are_preserved(self):
        text = console_view.format_screen({"connected": True, "account": {"trade_mode": 0},
            "positions": [{"symbol": "EURUSD", "digits": 5, "volume": 0.001,
                           "price_open": 1.23456, "price_current": 1.23458}]})
        self.assertIn("โหมด เดโม", text)
        self.assertIn("1.23456", text)
        self.assertIn("0.0010 lots", text)

    def test_profit_blue_loss_red_open_positions_green(self):
        with patch.object(console_view, "_ANSI", True):
            text = console_view.format_screen({"connected": True, "account": {"profit": -2, "currency": "USD"},
                "positions": [{"ticket": 1, "symbol": "XAUUSD", "profit": 3.5}]},
                {"mode": "demo", "net_pnl": -4})
        self.assertIn("\x1b[94m3.50\x1b[0m", text)
        self.assertIn("\x1b[91m-4.00\x1b[0m", text)
        self.assertIn("\x1b[91m-2.00 USD\x1b[0m", text)
        self.assertIn("\x1b[32m#1 XAUUSD", text)

    def test_no_analysis_prose_or_model_confidence_on_demo_screen(self):
        text = console_view.format_screen({"connected": True}, {"mode": "demo", "phase": "waiting",
            "status": "long analysis should not appear", "agents": [{"name": "market structure analyst",
            "action": "wait", "reason": "long reason", "strategy": "long strategy", "confidence": 0.9}],
            "response_count": 6, "round_count": 7, "next_review_seconds": 20}, elapsed_seconds=3)
        self.assertIn("บอท ....", text)
        self.assertIn("รอบ 7 | ตอบกลับ 6", text)
        self.assertIn("อีก 20s", text)
        for hidden in ("long analysis", "long reason", "long strategy", "0.9"):
            self.assertNotIn(hidden, text)


class RendererTests(unittest.TestCase):
    def tearDown(self):
        console_view.end_screen()

    def test_repeated_frames_home_cursor_without_scrolling_newlines(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True
            def fileno(self):
                return 1
        stream = Terminal()
        with patch.object(console_view, "_ANSI", True), patch.object(console_view.os, "get_terminal_size", return_value=os.terminal_size((40, 12))):
            for i in range(50):
                console_view.emit_screen("\n".join(f"row {j} " + "ข้อความ" * 12 for j in range(30)), stream)
        output = stream.getvalue()
        self.assertEqual(output.count("\x1b[?1049h"), 1)
        frames = output.split("\x1b[H")[1:]
        self.assertEqual(len(frames), 50)
        for frame in frames:
            self.assertLessEqual(frame.count("\n"), 10)
            self.assertTrue(frame.endswith("\x1b[J"))
            for line in frame.replace("\x1b[K", "").replace("\x1b[J", "").splitlines():
                visible = console_view._SGR.sub("", line)
                self.assertLessEqual(sum(console_view._cell_width(c) for c in visible), 39)
        console_view.end_screen()
        self.assertTrue(stream.getvalue().endswith("\x1b[?1049l"))

    def test_overflow_pages_keep_summary_and_all_trade_rows_available(self):
        text = "\n".join(f"row {i}" for i in range(70))
        first = console_view._viewport(text, 80, 25, 0)
        second = console_view._viewport(text, 80, 25, 8)
        self.assertEqual(first[:7], second[:7])
        self.assertEqual(first[-9:], second[-9:])
        self.assertNotEqual(first, second)
        all_pages = "\n".join("\n".join(console_view._viewport(text,80,25,t)) for t in range(0,160,8))
        for i in range(70):
            self.assertIn(f"row {i}\n", all_pages + "\n")

    def test_wrap_handles_combining_thai_and_wide_characters(self):
        text = "\x1b[94mกำไร 你好 ขึ้น\x1b[0m"
        lines = console_view._wrap_line(text, 8)
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join(console_view._SGR.sub("", line) for line in lines), console_view._SGR.sub("", text))
        for line in lines:
            self.assertLessEqual(sum(console_view._cell_width(c) for c in console_view._SGR.sub("", line)), 8)


if __name__ == "__main__":
    unittest.main()
