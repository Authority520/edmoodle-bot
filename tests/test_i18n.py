"""language: "en" — every message the bot can send is English (no Chinese characters left over)."""
import _src  # noqa: F401  (puts src/ on sys.path)
import json, re, tempfile, time, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import i18n, monitor, digest, codes, health, ontrack, portal, classify, bot
import test_digest

TZ = ZoneInfo("Asia/Kuala_Lumpur")
CJK = re.compile(r"[　-〿一-鿿＀-￯]")


class English(unittest.TestCase):
    def setUp(self):
        i18n.set_language("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.st = test_digest.make_state(self.tmp.name)
        now = datetime.now(TZ)
        st = self.st
        st.set_flag("moodle:unit_ids", json.dumps({"1": "ABC1003"}))
        st.put("moodle:materials:1", "a", {"name": "Assessment 1 (Weight: 20%)"})
        st.put("moodle:grades", "g", {"unit": "ABC1003", "name": "Assessment 1 (Weight: 20%)", "grade": "8.00", "range": "0–10"})
        st.put("moodle:grades", "h", {"unit": "ABC1002", "name": "Quiz", "grade": "7.00", "range": "0–10"})
        st.put("ed:lessons:1001", "9", {"id": 9, "title": "Old lesson", "status": "attempted",
                                         "availableAt": (now - timedelta(days=9)).isoformat()})
        st.put("portal:exams", "e", {"id": "e", "unit": "ABC1002", "kind": "Final exam", "location": "Hall A",
                                     "seat": "12", "start": (now + timedelta(days=5)).isoformat(),
                                     "end": (now + timedelta(days=5, hours=2)).isoformat()})
        st.put("ontrack:tasks", "1:1", {"project": 1, "unit": "ABC1001", "def": 1, "abbr": "1.1P", "name": "Task",
                                        "grade": 0, "relevant": True, "target": (now + timedelta(days=2)).date().isoformat(),
                                        "due": None, "status": "working_on_it", "new_comments": 1, "url": "u"})
        st.put("ontrack:tasks", "1:2", {"project": 1, "unit": "ABC1001", "def": 2, "abbr": "2.1P", "name": "Done",
                                        "grade": 0, "relevant": True, "target": None, "due": None, "status": "complete",
                                        "new_comments": 0, "url": "u"})
        c = codes.Code(unit="ABC1002", kind="applied", number=5, code="D4KP8", day=now.date().isoformat(),
                       source="Ed ABC1002 #1", posted=int(time.time()), time="3:00pm")
        st.put("codes:found", "k", codes.asdict(c))
        st.commit()
        self.cfg = monitor.deep_merge(monitor.DEFAULT_CONFIG, {"language": "en"})

    def tearDown(self):
        i18n.set_language("zh-CN")
        self.tmp.cleanup()

    def assertEnglish(self, text):
        self.assertTrue(text)
        self.assertIsNone(CJK.search(text), f"Chinese left in: {CJK.findall(text)[:5]} … {text[:300]}")

    def test_language_setting(self):
        for code, want in (("en", "en"), ("en-AU", "en"), ("English", "en"), ("zh-CN", "zh-CN"), (None, "zh-CN"), ("fr", "zh-CN")):
            self.assertEqual(i18n.set_language(code), want)
        i18n.set_language("en")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text('{"language": "zh-CN"}')
            monitor.load_config(p)
            self.assertFalse(i18n.is_en())
            p.write_text('{"language": "en"}')
            monitor.load_config(p)
            self.assertTrue(i18n.is_en())

    def test_commands(self):
        with patch.object(health, "login_status", lambda run_json: [("Moodle", True, "3 h left"), ("Portal", False, health.EXPIRED())]), \
             patch.object(health, "server_status", lambda cfg: [("disk", "Disk 50% used", True)]), \
             patch.object(portal, "credentials", return_value={"x": 1}):
            for name, handler in bot.HANDLERS.items():
                out = handler(self.cfg, TZ, self.st, []) if handler is bot.cmd_remind else handler(self.cfg, TZ, self.st)
                self.assertEnglish(out)
        self.assertIn("Commands", bot.cmd_help(self.cfg, TZ, self.st))
        self.assertEnglish(bot.cmd_remind(self.cfg, TZ, self.st, ["7", "12h"]))
        self.assertEnglish(bot.cmd_remind(self.cfg, TZ, self.st, ["reset"]))
        self.assertEnglish(bot.cmd_okta(self.cfg, TZ, ""))
        self.assertEnglish(" ".join(d for _, d in bot.commands()))
        self.assertEnglish("\n".join(bot.split_message("")))

    def test_briefings_and_calendar(self):
        for kind in ("daily", "weekly"):
            text = digest.briefing(kind, self.st, TZ, monitor.esc, None, ["Login check failed (X)"], {}, {"enabled": True})
            self.assertEnglish(text)
        self.assertIn("Morning briefing", digest.briefing("daily", self.st, TZ, monitor.esc))
        self.assertIn("D4KP8", digest.briefing("daily", self.st, TZ, monitor.esc, codes_cfg={"enabled": True}))
        self.assertEnglish(digest.build_ics(self.st, TZ))
        for o in digest.pass_outlook(self.st, {}):
            self.assertEnglish(digest.fmt_outlook(o, monitor.esc))
        self.assertEnglish(digest.fmt_wam(None) + digest.fmt_wam(70.0))
        self.assertEnglish(digest.fmt_left(timedelta(hours=30)) + digest.fmt_left(timedelta(minutes=5)) + digest.fmt_left(timedelta(-1)))

    def test_pushes(self):
        now = int(time.time())
        due = [{"id": 2, "activity_id": 22, "name": "A1", "type": "assign", "unit_code": "ABC1003 - x", "due_at": now + 5 * 3600}]
        news = {"news": []}
        def rj(cmd, timeout_seconds=120):
            j = " ".join(cmd)
            if j.startswith("moodle due"): return {"due": due}
            if "activities show 22" in j: return {"item": {"type": "assign", "submission_state": "draft"}}
            if j.startswith("moodle news"): return news
            return []
        with tempfile.TemporaryDirectory() as d, patch.object(monitor, "run_json", rj):
            st = monitor.State(Path(d) / "s.db")
            cfg = {"keepalive": False, "grades": False, "materials": False}
            monitor.check_moodle(cfg, st, TZ)
            due.append({"id": 3, "activity_id": 33, "name": "Quiz B", "type": "quiz", "unit_code": "ABC1003 - x", "due_at": now + 3600 * 50})
            news["news"].append({"id": 5, "name": "Exam venue changed", "unit_code": "ABC1003 - x",
                                 "post": {"message_text": "The final exam moved", "author": {"name": "Lecturer"}}})
            for k in list(st.db.execute("select name from flags where name like 'remind:%'")):
                st.clear_flag(k[0])
            lines = monitor.check_moodle({**cfg, "images": False}, st, TZ)
        text = "\n".join(lines)
        self.assertEnglish(text)
        self.assertIn("New task", text); self.assertIn("left:", text); self.assertIn("draft", text)
        self.assertIn("#exam", text); self.assertIn("#change", text)
        self.assertEnglish(codes.fmt_code(codes.stored_codes(self.st)[0], monitor.esc))
        self.assertEnglish(codes.summary(self.st, TZ, {}, monitor.esc))

    def test_exam_and_ontrack_pushes(self):
        start = int((datetime.now(TZ) + timedelta(hours=20)).timestamp() * 1000)
        body = {"errorFlags": {"exams": 0}, "events": [{"eventType": "exam", "uuid": "x", "start": {"time": start},
                "end": {"time": start + 7200000}, "data": {"unitCode": "ABC1002", "activityType": "Final exam",
                "timezoneLocation": "Kuala Lumpur"}, "location": {"data": {"description": "Hall B"}}}]}
        with tempfile.TemporaryDirectory() as d:
            st = monitor.State(Path(d) / "s.db")
            portal.check_exams({"minutes": 0}, st, TZ, monitor.esc, lambda: {"errorFlags": {"exams": 0}, "events": []})
            lines = portal.check_exams({"minutes": 0}, st, TZ, monitor.esc, lambda: body)
        self.assertEnglish("\n".join(lines)); self.assertIn("[Exam]", lines[0])
        self.assertEnglish(ontrack.summary(self.st, monitor.esc, datetime.now(TZ).date()))
        self.assertEqual(ontrack.label("fix_and_resubmit"), "Fix and resubmit")

    def test_health_and_alerts(self):
        line = health.login_line([("Moodle", False, health.EXPIRED()), ("Portal", False, "x"), ("Ed", True, "")], monitor.esc)
        self.assertEnglish(line); self.assertIn("Student portal", line)
        with patch.object(health, "server_status", lambda cfg: [("disk", "Disk 91% used", False)]):
            self.assertEnglish("\n".join(health.check_server({}, self.st, monitor.esc)))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cfg = d / "c.json"; db = d / "s.db"; sent = []
            cfg.write_text(json.dumps({"language": "en", "ed": {"enabled": False}, "codes": {"enabled": False},
                                       "calendar": {"enabled": False}, "health": {"enabled": False},
                                       "ontrack": {"enabled": False}, "exams": {"enabled": False}}))
            def boom(cmd, timeout_seconds=120): raise monitor.AuthFailure("x")
            with patch.object(monitor, "run_json", boom), patch.object(monitor, "telegram_send", sent.append):
                monitor.monitor(cfg, db)
            self.assertEnglish("\n".join(sent)); self.assertIn("Monash bot is online", sent[0])
        self.assertEqual(classify.badge("Final exam rescheduled")[1], " #change #exam")
        for bad in (["x"], ["99"], ["1", "2", "3", "4", "5", "6"]):
            with self.assertRaises(ValueError) as err:
                monitor.parse_remind(bad)
            self.assertEnglish(str(err.exception))


if __name__ == "__main__":
    unittest.main()
