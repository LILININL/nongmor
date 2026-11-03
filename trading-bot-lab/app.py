"""Gold demo trading from a command window, with durable decisions and fills."""

import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

from console_view import emit_screen, enable_ansi, end_screen, format_screen
from engine import Engine
from feed import LiveFeed
from demo_session import DemoSession, SingleInstance


ROOT = Path(__file__).resolve().parent
QUOTE_FIELDS = ["timestamp_ms", "broker_timestamp_ms", "monotonic_ms", "symbol",
                "bid", "ask", "ping_ms", "read_ms", "source"]


def run(feed, record, display=emit_screen, pause=time.sleep, controller_factory=None):
    engine = Engine() if controller_factory is None else None
    controller = None
    writer = csv.DictWriter(record, fieldnames=QUOTE_FIELDS)
    writer.writeheader()
    record.flush()
    started = time.monotonic()
    result, received_at = None, None
    attempts = updates = 0
    try:
        while True:
            try:
                attempts += 1
                display(format_screen(None, result, f"กำลังเชื่อม MT5 ครั้งที่ {attempts}…", time.monotonic() - started))
                feed.connect()
                if controller_factory is not None and controller is None:
                    controller = controller_factory(feed)
                while True:
                    snapshot = feed.trade_snapshot()
                    quote = feed.next_quote()
                    if quote is not None:
                        writer.writerow(quote)
                        record.flush()
                        if engine is not None:
                            result = engine.on_quote(quote)
                        received_at = time.monotonic()
                        updates += 1
                    snapshot["quote_age_seconds"] = None if received_at is None else time.monotonic() - received_at
                    if controller is not None:
                        result = controller.tick(snapshot, quote)
                    status = f"ราคาใหม่ {updates:,} ชุด | {feed.last_status}"
                    display(format_screen(snapshot, result, status, time.monotonic() - started))
                    pause(1)
            except RuntimeError as exc:
                display(format_screen(None, result, f"{exc} | ลองใหม่ใน 5 วินาที", time.monotonic() - started))
            finally:
                feed.close()
            pause(5)
    except KeyboardInterrupt:
        display("หยุดสนามทดลองแล้ว")
    finally:
        if controller is not None:
            controller.close()


def main():
    sys.stdout.reconfigure(line_buffering=True)
    ansi_enabled = enable_ansi()
    print("สนามทดลองบอททอง — Claude CLI วิเคราะห์ และส่งคำสั่งเฉพาะบัญชี Demo")
    print("กำลังเริ่มโปรแกรม… ไม่จำกัดแนวกลยุทธ์หรือล็อต นอกเหนือจากข้อกำหนดโบรกเกอร์")
    print("Ctrl+C หยุดบอท | สถานะที่เปิดไว้ยังอยู่ใน MT5 | เก็บผลจริงของ Demo รวมค่าธรรมเนียมใน Log")
    try:
        data_dir = ROOT / "data"
        data_dir.mkdir(exist_ok=True)
        def controller_factory(feed):
            controller = DemoSession(feed, data_dir)
            controller.journal.log("console_startup", {"ansi": ansi_enabled, "tty": sys.stdout.isatty()})
            return controller
        session = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        with SingleInstance(data_dir / "demo.lock"):
            with (data_dir / f"quotes-{session}.csv").open("x", encoding="utf-8", newline="") as record:
                run(LiveFeed(), record, controller_factory=controller_factory)
    except (OSError, ValueError, RuntimeError) as exc:
        end_screen()
        print(f"หยุดรับข้อมูล: {exc}")
        return 1
    finally:
        end_screen()
    print("หยุดบอทแล้ว | สถานะที่เปิดยังอยู่ใน MT5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
