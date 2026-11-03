"""ข้อมูลสมมติในเทสต์ใช้ตรวจตัวอ่านเท่านั้น ไม่ใช้วัดผลการเทรด."""

import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import collect


def row(**changes):
    result = dict(
        ts_recv="2025-09-22T00:00:00.000000001Z",
        ts_event="2025-09-22T00:00:00.000000000Z", rtype="160",
        publisher_id="1", instrument_id="123", action="T", side="B",
        price="3800.100000000", size="3", channel_id="0", order_id="10",
        flags="128", ts_in_delta="1", sequence="1", symbol="GCZ5",
    )
    result.update(changes)
    return result


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(row()))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "sample.csv"

    def inspect_rows(self, rows):
        self.path.write_bytes(csv_bytes(rows))
        return collect.inspect(self.path)

    def test_trades_not_double_counted_and_snapshots_excluded(self):
        result = self.inspect_rows([
            row(action="A", size="100", flags="160"),
            row(), row(action="F", side="A"), row(action="C", side="A"),
            row(side="A", size="2"), row(side="N", size="4"),
        ])
        self.assertEqual(result["snapshot_rows"], 1)
        self.assertEqual(result["trade_volume"], {
            "aggressive_buy": 3, "aggressive_sell": 2, "unknown_side": 4, "delta": 1,
        })
        self.assertFalse(result["book_reconstructed"])

    def test_rejects_one_nanosecond_reversal(self):
        with self.assertRaisesRegex(ValueError, "ย้อนลำดับ"):
            self.inspect_rows([row(ts_recv="2025-09-22T00:00:00.000000002Z"), row()])

    def test_time_order_checked_separately_per_instrument(self):
        self.assertEqual(self.inspect_rows([
            row(ts_recv="2025-09-22T00:00:00.000000002Z"), row(instrument_id="124"),
        ])["rows"], 2)

    def test_bad_rows_fail_instead_of_being_silently_skipped(self):
        for changes in (
            {"size": "-1"}, {"action": "X"}, {"rtype": "1"},
            {"price": "NaN"}, {"price": "3800100000000"},
            {"price": ""}, {"ts_recv": "2025-02-30T00:00:00.000000000Z"},
            {"flags": "64"}, {"flags": "16"}, {"flags": "256"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.inspect_rows([row(**changes)])

    def test_quality_flags_reported_not_hidden(self):
        result = self.inspect_rows([row(flags="140")])
        self.assertEqual(result["quality_flags"]["bad_receive_timestamp_rows"], 1)
        self.assertEqual(result["quality_flags"]["maybe_bad_book_rows"], 1)

    def test_clear_can_have_empty_price(self):
        self.assertEqual(self.inspect_rows([
            row(action="R", side="N", price="", size="0"),
        ])["actions"], {"R": 1})

    def test_download_is_bounded_and_keeps_source(self):
        response = io.BytesIO(csv_bytes([row(), row(), row()]))
        response.headers = {"Content-Type": "text/csv"}
        with patch.object(collect, "urlopen", return_value=response):
            result = collect.download_sample(self.path, 2)
        self.assertEqual(result["rows"], 2)
        self.assertTrue(self.path.with_suffix(".source.json").exists())
        with self.assertRaises(FileExistsError):
            collect.download_sample(self.path, 2)

    def test_invalid_download_leaves_no_final_file(self):
        response = io.BytesIO(csv_bytes([row(size="-1")]))
        response.headers = {"Content-Type": "text/csv"}
        with patch.object(collect, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                collect.download_sample(self.path, 1)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_suffix(".csv.part").exists())


if __name__ == "__main__":
    unittest.main()
