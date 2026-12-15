"""Log rotation, mode switching and retention in an isolated log directory."""
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "UmiOCR-data/py_src/imports"))
import hourly_log as hourly
import umi_log

MIB = 1024 ** 2


class HourlyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime(2026, 12, 16, 18, 30)
        self.handler = hourly.HourlyLog(self.root)
        self.addCleanup(self.handler.close)

    def make(self, name, size=1):
        path = self.root / name
        with path.open("wb") as f:
            f.truncate(size)
        return path

    def emit(self, level, msg, when=None):
        rec = logging.LogRecord("Umi-OCR.native.llama", level, "test.py", 22, msg, (), None)
        rec.created = (when or self.now).timestamp()
        self.handler.handle(rec)
        self.handler.flush()

    def test_switch_trims_debug_first_synchronously_via_settings(self):
        # Same-hour files are independent. Changing back to ERROR must not need
        # a subsequent log event to enforce the lower total.
        now = datetime.now()
        old = self.make(hourly.hour_name(now-timedelta(hours=2), False), 5*MIB)
        recent = self.make(hourly.hour_name(now, False), 6*MIB)
        debug = self.make(hourly.hour_name(now, True), 3*MIB)
        level = umi_log.logger.level
        self.addCleanup(umi_log.logger.setLevel, level)
        self.addCleanup(setattr, umi_log, "Save_Log_Level", umi_log.Save_Log_Level)
        with patch.object(umi_log.logger, "hourly", self.handler), patch.object(umi_log.logger, "handlers", [self.handler]):
            self.assertTrue(umi_log.change_save_log_level("DEBUG"))
            self.assertEqual(self.handler.limit, 100*MIB)
            self.assertTrue(all(p.exists() for p in (old, recent, debug)))
            self.assertTrue(umi_log.change_save_log_level("ERROR"))
            self.assertEqual(self.handler.limit, 10*MIB)
            self.assertEqual(list(self.root.iterdir()), [recent])
            self.assertEqual(recent.stat().st_size, 6*MIB)

    def test_only_remove_debug_until_under_limit(self):
        error = self.make("2026.12.14_18-19.log", 5*MIB)
        older = self.make("2026.12.15_18-19_debug.log", 6*MIB)
        latest = self.make("2026.12.16_18-19_debug.log", 5*MIB)
        self.handler.configure(True, self.now)
        self.handler.configure(False, self.now)
        self.assertFalse(older.exists())
        self.assertEqual(set(self.root.iterdir()), {error, latest})

    def test_cleanup_and_midnight(self):
        keep = self.make("notes.txt")
        fresh = self.make("2026.12.06_19-20.log")
        for name in ("2026.12.06_18-19.log", "2026.02.30_12-13.log", "2026.12.16_17-20.log",
                     "llama-1.log", "log_2026.jsonl.txt.1", "umi-paddlevl-worker-x.log"):
            self.make(name)
        self.make("2026.12.16_17-18_debug.log", 101*MIB)
        self.handler.configure(True, self.now)
        self.assertEqual(set(self.root.iterdir()), {keep, fresh})
        self.emit(logging.INFO, "before", self.now.replace(hour=23))
        self.emit(logging.INFO, "after", self.now+timedelta(hours=6))
        self.assertTrue((self.root/"2026.12.16_23-00_debug.log").exists())
        self.assertTrue((self.root/"2026.12.17_00-01_debug.log").exists())

    def test_one_hour_two_files_no_copy_or_unrelated_logs(self):
        self.handler.configure(False, self.now)
        self.emit(logging.WARNING, "warning")
        self.emit(logging.INFO, "normal")
        self.assertFalse(list(self.root.iterdir()))
        self.emit(logging.ERROR, "error")
        self.handler.configure(True, self.now)
        self.emit(logging.DEBUG, "api_key=secret")
        self.emit(logging.INFO, "ordinary")
        self.emit(logging.ERROR, "abnormal")
        self.handler.configure(False, self.now)
        self.emit(logging.CRITICAL, "critical")
        def read(name):
            return [json.loads(s)["message"] for s in (self.root/name).read_text("utf8").splitlines()]
        self.assertEqual(read("2026.12.16_18-19.log"), ["error", "critical"])
        self.assertEqual(read("2026.12.16_18-19_debug.log"), ["api_key=<redacted>", "ordinary", "abnormal"])

    def test_twenty_five_hours_reopen_and_concurrent_writers(self):
        import concurrent.futures
        start = self.now.replace(hour=0)
        self.handler.configure(True, start)
        for hour in range(25):
            self.emit(logging.INFO, "hour", start+timedelta(hours=hour))
        self.assertEqual(len(list(self.root.glob("2026.12.16_*.log"))), 24)
        now = start + timedelta(hours=24)
        self.handler.close()
        self.handler = hourly.HourlyLog(self.root)
        self.addCleanup(self.handler.close)
        self.handler.configure(True, now)
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda i: self.emit(logging.DEBUG, f"thread-{i}", now), range(100)))
        target = self.root / "2026.12.17_00-01_debug.log"
        messages = [json.loads(s)["message"] for s in target.read_text("utf8").splitlines()]
        self.assertEqual(messages[0], "hour")
        self.assertCountEqual(messages[1:], [f"thread-{i}" for i in range(100)])

    def test_debug_aggregate_ceiling_and_secrets(self):
        old = self.make("2026.12.16_12-13.log", 45*MIB)
        new = self.make("2026.12.16_16-17_debug.log", 60*MIB)
        self.handler.configure(True, self.now)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.emit(logging.DEBUG, '{"password":"secret value"} Authorization: Bearer secret')
        self.assertNotIn("secret", (self.root/"2026.12.16_18-19_debug.log").read_text("utf8"))
        self.handler.configure(False, self.now)
        self.assertFalse(new.exists())
        self.assertLessEqual(sum(p.stat().st_size for p in self.root.iterdir()), 10*MIB)

    def test_active_hour_keeps_whole_recent_lines(self):
        with patch.object(hourly, "ERROR_BYTES", 4096):
            self.handler.configure(False, self.now)
            for n in range(200):
                self.emit(logging.ERROR, str(n))
            path, = self.root.iterdir()
            self.assertLessEqual(path.stat().st_size, 4096)
            lines = [json.loads(s)["message"] for s in path.read_text("utf8").splitlines()]
            self.assertGreater(len(lines), 1)
            self.assertEqual(lines, [str(i) for i in range(200-len(lines), 200)])


if __name__ == "__main__":
    unittest.main()
