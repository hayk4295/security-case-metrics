import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import case_metrics as cm

ROOT = Path(__file__).resolve().parent
SNAPSHOT = "2026-01-07T10:00:00Z"


class MetricsTests(unittest.TestCase):
    def test_sample_cli(self):
        result = self.invoke(ROOT / "cases.example.jsonl")
        self.assertEqual(result.returncode, 0, result.stderr)
        by = json.loads(result.stdout)["by_severity"]
        self.assertEqual((by["high"]["cases"], by["high"]["open"],
                          by["high"]["open_unacknowledged"]), (3, 2, 1))
        self.assertEqual(by["high"]["acknowledgment"],
                         {"count": 2, "p50_seconds": 300, "p95_seconds": 900})
        self.assertEqual(by["high"]["resolution"]["p95_seconds"], 1800)
        self.assertEqual(by["medium"]["acknowledgment"]["count"], 0)
        self.assertEqual(by["medium"]["resolution"]["p50_seconds"], 3600)
        self.assertEqual(by["low"]["resolution"]["p50_seconds"], 0)
        self.assertIsNone(by["critical"]["resolution"]["p50_seconds"])

    def test_invalid_cases_do_not_emit_partial_report(self):
        valid = {"case_id": "good", "severity": "high",
                 "opened_at": "2026-01-07T09:00:00Z"}
        patterns = [
            {**valid},
            {**valid, "case_id": "bad", "severity": "urgent"},
            {**valid, "case_id": "bad", "opened_at": "2026-01-07T09:00:00"},
            {**valid, "case_id": "bad", "opened_at": "2026-01-07T10:00:01Z"},
            {**valid, "case_id": "bad", "acknowledged_at": "2026-01-07T08:59:00Z"},
            {**valid, "case_id": "bad", "acknowledged_at": "2026-01-07T09:30:00Z",
             "resolved_at": "2026-01-07T09:20:00Z"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "bad.jsonl"
            for bad in patterns:
                with self.subTest(bad=bad):
                    sample.write_text(json.dumps(valid) + "\n" + json.dumps(bad))
                    result = self.invoke(sample)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("line 2:", result.stderr)

    def test_rejects_duplicate_key(self):
        with self.assertRaisesRegex(ValueError, "line 2: duplicate JSON key"):
            cm.report(["\n", '{"case_id":"x","case_id":"y"}'], cm.utc(SNAPSHOT))

    def test_nearest_rank(self):
        sample = list(range(20, 0, -1))
        self.assertEqual(cm.summary(sample),
                         {"count": 20, "p50_seconds": 10, "p95_seconds": 19})

    def test_offset_and_subseconds(self):
        row = {"case_id": "A", "severity": "low", "opened_at": "2026-01-07T09:00:00Z",
               "acknowledged_at": "2026-01-07T13:00:00.500+04:00"}
        bucket = cm.report([json.dumps(row)], cm.utc(SNAPSHOT))["by_severity"]["low"]
        self.assertEqual(bucket["acknowledgment"]["p50_seconds"], 0.5)
        self.assertEqual(bucket["open_unacknowledged"], 0)

    @staticmethod
    def invoke(path):
        return subprocess.run([sys.executable, str(ROOT / "case_metrics.py"),
                               str(path), "--as-of", SNAPSHOT],
                              cwd=ROOT, capture_output=True, text=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
