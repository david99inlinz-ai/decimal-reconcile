import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from decimal_reconcile import main


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def ledger(self, name, rows):
        path = self.root / name
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "amount"])
            writer.writerows(rows)
        return path

    def compare(self, a, b, *opts):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main([str(a), str(b), "--key", "id", "--column", "amount", *opts])
        return status, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()

    def test_offsetting_differences_and_missing_rows(self):
        a = self.ledger("a", [("a", "5"), ("b", "5"), ("gone", "3")])
        b = self.ledger("b", [("b", "4"), ("a", "6"), ("new", "3")])
        status, report, _ = self.compare(a, b, "--limit", "1")
        self.assertEqual((status, report["imported_minus_source"]), (1, "0.00"))
        self.assertEqual(report["counts"], {"changed": 2, "missing_from_import": 1, "extra_in_import": 1})
        self.assertEqual(report["omitted_details"], 3)
        self.assertEqual(report["differences"][0]["key"], "a")

    def test_wide_numbers_and_reordered_keys(self):
        rows = [("001", "9" * 80 + ".01"), ("1", "-0.01000")]
        a = self.ledger("a", rows)
        b = self.ledger("b", reversed(rows))
        status, report, _ = self.compare(a, b)
        self.assertEqual(status, 0)
        self.assertEqual(report["source_total"], "9" * 80 + ".00")
        self.assertEqual(report["source_rows"], 2)

    def test_invalid_scale_amounts_and_keys(self):
        for rows in [[("x","0.001")], [("x","1e2")], [("","0")], [("x","1"),("x","2")], [("x","NaN")]]:
            with self.subTest(rows=rows):
                path = self.ledger("bad", rows)
                rc, report, err = self.compare(path, path)
                self.assertEqual((rc, report), (2, None))
                self.assertIn("error:", err)

    def test_empty_and_zero_scale(self):
        a = self.ledger("a", [])
        b = self.ledger("b", [("different", "-0.00")])
        status, report, _ = self.compare(a, b, "--scale", "0")
        self.assertEqual((status, report["source_total"], report["imported_total"]), (1, "0", "0"))
        self.assertEqual(report["differences"][0]["kind"], "extra_in_import")

    def test_late_fraction_through_real_cli(self):
        a = self.ledger("source", ((str(n), "10" if n < 21000 else "0.49") for n in range(21001)))
        b = self.ledger("export", ((str(n), "10" if n < 21000 else "0") for n in range(21001)))
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("decimal_reconcile.py")), str(a), str(b),
               "--key", "id", "--column", "amount"]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual((report["source_total"], report["imported_total"]), ("210000.49", "210000.00"))
        self.assertEqual(report["differences"], [{"kind":"changed", "key":"21000", "source":"0.49", "imported":"0.00"}])


if __name__ == "__main__":
    unittest.main()
