"""ขั้นแรก: รับตัวอย่าง MBO สาธารณะและตรวจข้อมูล โดยไม่มีการส่งคำสั่งซื้อขาย."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
SAMPLE_URL = (
    "https://hist.databento.com/v0/dataset/sample/download/"
    "glbx.mdp3/mbo?sample_type=futures"
)
FIELDS = {
    "ts_recv", "ts_event", "rtype", "publisher_id", "instrument_id",
    "action", "side", "price", "size", "channel_id", "order_id",
    "flags", "ts_in_delta", "sequence", "symbol",
}
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{9}Z")
ACTION_NAMES = {
    "A": "เพิ่มคำสั่ง", "M": "แก้ไขคำสั่ง", "C": "ลด/ลบคำสั่ง",
    "R": "ล้างสมุดคำสั่ง", "T": "ซื้อขายจริง", "F": "คำสั่งรอถูกจับคู่",
    "N": "ไม่มีการเปลี่ยนคำสั่ง",
}


def check_header(header):
    if not header or not FIELDS.issubset(header) or len(header) != len(set(header)):
        raise ValueError("หัวตารางไม่ใช่ MBO CSV ที่รองรับ หรือมีชื่อช่องซ้ำ")


def inspect(path):
    actions, trades, quality = Counter(), Counter(), Counter()
    symbols, previous = {}, {}
    rows = snapshots = 0
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        check_header(reader.fieldnames)
        for line, row in enumerate(reader, 2):
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("จำนวนช่องข้อมูลไม่ตรงหัวตาราง")
                if row["rtype"] != "160":
                    raise ValueError("ชนิดเรคคอร์ดไม่ใช่ MBO")
                action, side = row["action"], row["side"]
                if action not in ACTION_NAMES or side not in {"A", "B", "N"}:
                    raise ValueError("ชนิดเหตุการณ์หรือฝั่งคำสั่งไม่รองรับ")
                for name in ("ts_recv", "ts_event"):
                    if not TIMESTAMP.fullmatch(row[name]):
                        raise ValueError("เวลาต้องเป็น UTC พร้อมทศนิยม 9 หลัก")
                    datetime.fromisoformat(row[name])
                for name in ("publisher_id", "instrument_id", "size", "channel_id",
                             "order_id", "flags", "sequence"):
                    if not row[name].isascii() or not row[name].isdigit():
                        raise ValueError(f"{name} ต้องเป็นจำนวนเต็มไม่ติดลบ")
                size, flags = int(row["size"]), int(row["flags"])
                if flags > 255:
                    raise ValueError("flags เกินขอบเขต 8 บิต")
                if flags & (64 | 16):
                    raise ValueError("ข้อมูลเป็นระดับราคา ไม่ใช่คำสั่งรายตัว")
                price = row["price"]
                if price:
                    # shortcut: รับเฉพาะ CSV ราคา decimal, เพิ่ม raw-price mode เมื่อมีไฟล์ชนิดนั้นจริง
                    if "." not in price or not Decimal(price).is_finite():
                        raise ValueError("ต้องใช้ CSV ราคา decimal ที่มีจุดทศนิยม")
                elif action not in {"R", "N"}:
                    raise ValueError("เหตุการณ์คำสั่งหรือซื้อขายไม่มีราคา")
                if action in {"A", "M", "C", "F"} and side == "N":
                    raise ValueError("เหตุการณ์คำสั่งรอไม่มีฝั่งซื้อ/ขาย")
                if action == "R" and side != "N":
                    raise ValueError("เหตุการณ์ล้างสมุดคำสั่งมีฝั่งไม่ถูกต้อง")
                if not row["symbol"]:
                    raise ValueError("ไม่มีชื่อสัญญา")
                key = (row["publisher_id"], row["instrument_id"])
                stamp = row["ts_recv"]
                if stamp < previous.get(key, stamp):
                    raise ValueError("เวลารับข้อมูลย้อนลำดับภายในสัญญาเดียวกัน")
                previous[key] = stamp
            except (ValueError, InvalidOperation) as exc:
                raise ValueError(f"แถว {line}: {exc}") from exc

            rows += 1
            info = symbols.setdefault(row["symbol"], {
                "rows": 0, "first_ts_recv": stamp, "last_ts_recv": stamp,
            })
            info["rows"] += 1
            info["first_ts_recv"] = min(info["first_ts_recv"], stamp)
            info["last_ts_recv"] = max(info["last_ts_recv"], stamp)
            actions[action] += 1
            snapshots += bool(flags & 32)
            quality["bad_receive_timestamp_rows"] += bool(flags & 8)
            quality["maybe_bad_book_rows"] += bool(flags & 4)
            if action == "T" and not flags & 32:
                # F เป็นฝั่งคำสั่งรอของการจับคู่เดียวกัน จึงไม่นับปริมาณซ้ำกับ T
                trades[side] += size
    if not rows:
        raise ValueError("ไฟล์ไม่มีรายการข้อมูล")
    return {
        "rows": rows, "symbols": symbols, "actions": dict(actions),
        "snapshot_rows": snapshots, "non_snapshot_rows": rows - snapshots,
        "trade_volume": {
            "aggressive_buy": trades["B"], "aggressive_sell": trades["A"],
            "unknown_side": trades["N"], "delta": trades["B"] - trades["A"],
        },
        "quality_flags": dict(quality),
        "book_reconstructed": False,
        "notes": [
            "นับปริมาณซื้อขายจาก T เท่านั้น ไม่รวม F และไม่รวมข้อมูล snapshot",
            "C อาจตามหลัง F เพื่อปรับสมุดคำสั่ง จึงไม่ใช่การถอนโดยสมัครใจทั้งหมด",
            "ยังไม่ได้ตรวจช่องว่าง sequence หรือสร้างสมุดคำสั่ง",
            "ผลนี้ตรวจรูปแบบและลำดับเวลารับ ไม่ได้ยืนยันความครบถ้วนหรือกำไร",
        ],
    }


def download_sample(destination, limit):
    if not 1 <= limit <= 1_000_000:
        raise ValueError("จำนวนตัวอย่างต้องอยู่ระหว่าง 1 ถึง 1,000,000 รายการ")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("มีไฟล์ตัวอย่างอยู่แล้ว ใช้คำสั่ง inspect อ่านไฟล์เดิม")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".csv.part")
    created = False
    digest, count, byte_count = hashlib.sha256(), 0, 0
    try:
        with urlopen(SAMPLE_URL, timeout=30) as response:
            if "text/csv" not in response.headers.get("Content-Type", ""):
                raise ValueError("ผู้ให้บริการไม่ได้ส่งข้อมูล CSV")
            with temporary.open("xb") as output:
                created = True
                header = response.readline(8192)
                check_header(next(csv.reader([header.decode("utf-8-sig")])))
                output.write(header)
                digest.update(header)
                byte_count += len(header)
                for _ in range(limit):
                    record = response.readline(8192)
                    if not record:
                        break
                    if not record.endswith(b"\n"):
                        raise ValueError("ข้อมูลถูกตัดกลางแถว หรือแถวยาวเกินขอบเขต")
                    byte_count += len(record)
                    if byte_count > 256 * 1024 * 1024:
                        raise ValueError("ตัวอย่างใหญ่เกินขอบเขต 256 MB")
                    output.write(record)
                    digest.update(record)
                    count += 1
        summary = inspect(temporary)
        temporary.rename(destination)
        manifest = {
            "source": SAMPLE_URL, "dataset": "GLBX.MDP3", "schema": "mbo",
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
            "rows": count, "requested_row_limit": limit,
            "scope": "bounded_prefix_of_public_sample_not_full_session",
            "bytes": byte_count, "sha256": digest.hexdigest(),
            "target": "GC futures research for XAUUSD; ES sample only tests ingestion",
        }
        destination.with_suffix(".source.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        return summary
    finally:
        if created:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample = commands.add_parser("sample", help="รับตัวอย่างสาธารณะฟรี ไม่ใช้ API key")
    sample.add_argument("--rows", type=int, default=100_000, help="จำนวนแถวสูงสุด")
    sample.add_argument("--output", type=Path, default=ROOT / "data" / "sample.csv")
    examine = commands.add_parser("inspect", help="ตรวจ MBO CSV ราคา decimal")
    examine.add_argument("path", type=Path)
    args = parser.parse_args()
    path = args.output if args.command == "sample" else args.path
    try:
        summary = download_sample(path, args.rows) if args.command == "sample" else inspect(path)
        report = path.with_suffix(".report.json")
        report.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"ทำไม่สำเร็จ: {exc}", file=sys.stderr)
        return 1
    print(f"ตรวจแล้ว {summary['rows']:,} รายการ | ข้อมูลตั้งต้น {summary['snapshot_rows']:,} รายการ")
    print("สัญญาที่พบ: " + ", ".join(summary["symbols"]))
    for action, count in sorted(summary["actions"].items()):
        print(f"  {ACTION_NAMES[action]} ({action}): {count:,} รายการ")
    volume = summary["trade_volume"]
    print(f"ปริมาณไล่ซื้อ {volume['aggressive_buy']:,} | ไล่ขาย {volume['aggressive_sell']:,}")
    print(f"รายงาน: {report}")
    print("เป็นการตรวจข้อมูลเท่านั้น ยังไม่มีสัญญาณหรือผลทดสอบกำไร")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
