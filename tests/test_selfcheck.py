"""Regression tests for the 2026-12 self-check: undelivered pushes, long messages, reminders, countdowns."""
import _src  # noqa: F401  (puts src/ on sys.path)
import tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
import monitor, ontrack, portal
from test_monitor import Fake, T

TZ = ZoneInfo("Asia/Kuala_Lumpur")
CFG = ('{"codes":{"enabled":false},"calendar":{"enabled":false},"health":{"enabled":false},'
       '"ontrack":{"enabled":false},"exams":{"enabled":false}}')


class Outbox(unittest.TestCase):
    def test_updates_survive_a_telegram_outage(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; cfg.write_text(CFG); db = d / "s.db"
            fake, sent = Fake(), []
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)  # baseline
            fake.threads = [T(2, "during the outage", "announcement")] + fake.threads

            def down(text):
                raise RuntimeError("Telegram request failed: URLError")
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", down):
                self.assertEqual(monitor.monitor(cfg, db), 1)
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)
                self.assertTrue(any("during the outage" in s for s in sent))
                n = len(sent)
                monitor.monitor(cfg, db)
                self.assertEqual(len(sent), n)  # delivered once, outbox cleared

    def test_partial_send_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; cfg.write_text(CFG); db = d / "s.db"
            fake, sent = Fake(), []
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)
            fake.threads = [T(i, f"thread {i} " + "x" * 600, "announcement") for i in range(10, 20)] + fake.threads
            calls = []

            def flaky(text):  # first chunk goes through, then Telegram fails
                calls.append(text)
                if len(calls) > 1:
                    raise RuntimeError("Telegram HTTP 502")
                sent.append(text)
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", flaky):
                monitor.monitor(cfg, db)
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)
            body = "\n".join(sent)
            for i in range(10, 20):
                self.assertIn(f"thread {i} ", body)


class QueueRollback(unittest.TestCase):
    def test_failed_check_drops_its_queued_albums(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; cfg.write_text(CFG); db = d / "s.db"
            monitor.POST_QUEUE.clear()

            def ed_fails(cfg_, state, tz):
                monitor.POST_QUEUE.append(("album", ["https://x/img.png"]))
                raise RuntimeError("threads list timed out")
            fake, sent = Fake(), []
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append), \
                    patch.object(monitor, "check_ed", ed_fails), patch.object(monitor, "flush_posts", lambda dry: None):
                monitor.monitor(cfg, db)
            self.assertEqual(monitor.POST_QUEUE, [])


class Chunks(unittest.TestCase):
    def test_overlong_item_is_split_not_truncated(self):
        line = "\n".join(f"<b>row {i}</b> " + "y" * 80 for i in range(80))  # ~7000 chars in one item
        parts = monitor.make_chunks("hdr", [line])
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 3900 for p in parts))
        self.assertIn("row 79", parts[-1])


class Briefing(unittest.TestCase):
    def test_long_briefing_is_split(self):
        import digest
        sent = []
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; cfg.write_text(CFG)
            with patch.object(monitor, "run_json", lambda *a, **k: []), \
                    patch.object(digest, "briefing", lambda *a, **k: "\n".join("z" * 100 for _ in range(60))), \
                    patch.object(monitor, "telegram_send", sent.append):
                monitor.send_briefing(cfg, d / "s.db", "weekly", False)
        self.assertGreater(len(sent), 1)
        self.assertTrue(all(len(s) <= 3900 for s in sent))


class OnTrackReminders(unittest.TestCase):
    def test_each_threshold_fires(self):
        from test_ontrack import fake_get
        with tempfile.TemporaryDirectory() as d:
            st = monitor.State(Path(d) / "s.db")
            target = (datetime.now(TZ).date() + timedelta(days=10)).isoformat()
            run = lambda: ontrack.check_ontrack({"reminder_hours": [72, 24]}, st, TZ, monitor.esc, fake_get(target=target))  # noqa: E731
            run()  # baseline
            fired = []
            for left_h in (40, 10, 2):
                now = datetime.combine(datetime.fromisoformat(target).date(), datetime.min.time(), TZ) \
                    + timedelta(hours=23, minutes=59) - timedelta(hours=left_h)
                with patch.object(ontrack, "datetime", wraps=datetime) as dt:
                    dt.now.side_effect = lambda tz=None, now=now: now
                    fired.append(sum("⏰" in x for x in run()))
            self.assertEqual(fired, [1, 1, 0])  # 72h reminder, then 24h reminder, then nothing


class ExamCountdown(unittest.TestCase):
    def test_tomorrow_morning_is_one_day(self):
        x = {"unit": "ABC1001", "kind": "Exam", "start": "2026-12-10T09:00:00+08:00", "end": "2026-12-10T11:00:00+08:00"}
        self.assertIn("还有 1 天", portal.fmt_exam(x, monitor.esc, datetime(2026, 12, 9, 20, 0, tzinfo=TZ)))
        self.assertIn("今天", portal.fmt_exam(x, monitor.esc, datetime(2026, 12, 10, 7, 0, tzinfo=TZ)))


class GradeDuplicates(unittest.TestCase):
    def test_same_name_twice_is_not_renotified(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; cfg.write_text(CFG); db = d / "s.db"
            fake, sent = Fake(), []
            fake.grades = [{"course_name": "ABC1001", "items": [{"name": "Category total", "grade": "8.00"},
                                                                {"name": "Category total", "grade": "9.00"}]}]
            with patch.object(monitor, "run_json", fake), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)
                n = len(sent)
                monitor.monitor(cfg, db)
                monitor.monitor(cfg, db)
            self.assertEqual(len(sent), n)


if __name__ == "__main__":
    unittest.main()
