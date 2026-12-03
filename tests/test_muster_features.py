"""Features adopted from Muster: classification, /remind, pass outlook, exams, weeks/files, submissions."""
import _src  # noqa: F401  (puts src/ on sys.path)
import json, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import bot, classify, digest, monitor, portal

TZ = ZoneInfo("Asia/Kuala_Lumpur")


def state(d):
    return monitor.State(Path(d) / "s.db")


class Classify(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(classify.badge("Final exam venue changed"), ("🚨 ", " #变更 #考试"))
        self.assertEqual(classify.badge("Week 5 slides uploaded"), ("", " #资料"))
        self.assertEqual(classify.badge("Quiz 2 grades released"), ("", " #测验 #成绩"))
        self.assertEqual(classify.badge("Help with recursion?"), ("", ""))
        self.assertEqual(classify.badge("Exam question", staff=False), ("", " #考试"))  # students never get 🚨

    def test_moodle_news_tagged(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            news = [{"id": 1, "name": "Old", "unit_code": "ABC1002 - x"}]
            def rj(cmd, timeout_seconds=120):
                return news if cmd[:2] == ["moodle", "news"] else []
            cfg = {"keepalive": False, "grades": False, "materials": False, "images": False}
            with patch.object(monitor, "run_json", rj):
                monitor.check_moodle(cfg, st, TZ)
                news.append({"id": 2, "name": "Assessment 2 deadline extended", "unit_code": "ABC1002 - x",
                             "post": {"message_text": "The due date has been extended to Friday."}})
                lines = monitor.check_moodle(cfg, st, TZ)
            self.assertTrue(lines[0].startswith("🚨 📣"))
            self.assertIn("#变更", lines[0])


class Remind(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(monitor.parse_remind(["7", "3", "1"]), [168, 72, 24])
        self.assertEqual(monitor.parse_remind(["2", "12h"]), [48, 12])
        for bad in (["x"], ["0"], ["30"], ["1", "2", "3", "4", "5", "6"]):
            with self.assertRaises(ValueError):
                monitor.parse_remind(bad)

    def test_command_overrides_config(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            cfg = monitor.deep_merge(monitor.DEFAULT_CONFIG, {})
            self.assertIn("3 天、1 天、3 小时", bot.cmd_remind(cfg, TZ, st, []))
            self.assertIn("7 天、2 天", bot.cmd_remind(cfg, TZ, st, ["7", "2"]))
            monitor.apply_reminders(st, cfg)
            self.assertEqual(cfg["moodle"]["reminder_hours"], [168, 48])
            self.assertEqual(cfg["ontrack"]["reminder_hours"], [168, 48])
            bot.cmd_remind(cfg, TZ, st, ["reset"])
            self.assertIsNone(monitor.custom_reminders(st))
            self.assertEqual(monitor.reminder_hours(st, monitor.deep_merge(monitor.DEFAULT_CONFIG, {})), [72, 24, 3])


class Outlook(unittest.TestCase):
    def test_needed_average(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            st.set_flag("moodle:unit_ids", json.dumps({"2003": "ABC1003"}))
            for i, (name, w) in enumerate([("Assessment 1", 20), ("Assessment 2", 15), ("Assessment 3", 25), ("Assessment 4", 30)]):
                st.put("moodle:materials:2003", str(i), {"id": i, "name": f"{name} (Weight: {w}%)", "type": "assign"})
            st.put("moodle:grades", "a1", {"unit": "ABC1003", "name": "Assessment 1 (Weight: 20%)", "grade": "8.00", "range": "0–10"})
            st.put("moodle:grades", "q", {"unit": "ABC1003", "name": "Week 1 Pre-reading Quiz", "grade": "10.00", "range": "0–10"})
            [o] = digest.pass_outlook(st, {})
            self.assertAlmostEqual(o["earned"], 16)
            self.assertEqual(o["graded_weight"], 20)
            self.assertAlmostEqual(o["pending"], 80)
            self.assertAlmostEqual(o["need_avg"], (50 - 16) / 80 * 100)
            self.assertAlmostEqual(o["unlisted"], 10)
            text = digest.fmt_outlook(o, monitor.esc)
            self.assertIn("已拿 <b>16</b> / 20 分", text)
            self.assertIn("及格还差 34.0 分", text)
            self.assertIn("10% 在 Moodle 没标占比", text)
            # config group weight for the quizzes
            [o2] = digest.pass_outlook(st, {"ABC1003": {"pre-reading quiz": 10}})
            self.assertAlmostEqual(o2["earned"], 26)
            self.assertAlmostEqual(o2["unlisted"], 0)

    def test_passed(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            st.put("moodle:grades", "a", {"unit": "ABC1", "name": "Exam (Weight: 60%)", "grade": "90.00", "range": "0–100"})
            [o] = digest.pass_outlook(st, {})
            self.assertEqual(o["outcome"], "passed")
            self.assertIn("已过 50 分及格线", digest.fmt_outlook(o, monitor.esc))


def exam_body(start_ms=1794787200000, room="Room 100. Seat Number: 12", flags=0):
    return {"errorFlags": {"exams": flags}, "events": [
        {"uuid": "e1", "eventType": "exam", "start": {"time": start_ms}, "end": {"time": start_ms + 7_200_000},
         "data": {"unitCode": "ABC1002", "unitTitle": "Systems", "activityType": "Final exam",
                  "timezoneLocation": "Kuala Lumpur", "campus": "MA", "notes": "Arrive early"},
         "location": {"data": {"description": room}}},
        {"eventType": "class", "start": {"time": start_ms}, "end": {"time": start_ms + 1}}]}


class Exams(unittest.TestCase):
    def test_parse(self):
        [x] = portal.parse_exams(exam_body())
        self.assertEqual((x["unit"], x["seat"]), ("ABC1002", "12"))
        self.assertTrue(x["start"].endswith("+08:00"))
        with self.assertRaises(portal.ExamsUnavailable):
            portal.parse_exams(exam_body(flags=1))

    def test_new_change_and_reminder(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            cfg = {"minutes": 0, "exam_reminder_hours": [168, 24]}
            far = int((datetime.now(TZ) + timedelta(days=20)).timestamp() * 1000)
            self.assertEqual(portal.check_exams(cfg, st, TZ, monitor.esc, lambda: exam_body(far)), [])  # baseline
            moved = portal.check_exams(cfg, st, TZ, monitor.esc, lambda: exam_body(far, "Room 200. Seat Number: 7"))
            self.assertEqual(len(moved), 1)
            self.assertIn("地点、座位有变化", moved[0])
            soon = int((datetime.now(TZ) + timedelta(hours=20)).timestamp() * 1000)
            lines = portal.check_exams(cfg, st, TZ, monitor.esc, lambda: exam_body(soon, "Room 200. Seat Number: 7"))
            self.assertTrue(any("开始时间" in l for l in lines))
            self.assertTrue(any("明天考试" in l for l in lines))
            again = portal.check_exams(cfg, st, TZ, monitor.esc, lambda: exam_body(soon, "Room 200. Seat Number: 7"))
            self.assertEqual(again, [])  # reminders once only
            with patch.object(portal, "credentials", return_value={"x": 1}):
                self.assertIn("考试安排", portal.summary(st, TZ, monitor.esc))
                brief = digest.briefing("daily", st, TZ, monitor.esc)
            self.assertIn("考试倒计时", brief)

    def test_token_rotation_saved(self):
        with tempfile.TemporaryDirectory() as d:
            cred = Path(d) / "portal.json"
            cred.write_text(json.dumps({"apiKey": "k", "refreshToken": "old", "uid": "u1"}))
            with patch.object(portal, "CRED_FILE", cred), \
                 patch.object(portal, "_http", return_value=(200, {}, {"id_token": "T", "refresh_token": "new", "user_id": "u1"})):
                self.assertEqual(portal.id_token(portal.credentials()), "T")
            self.assertEqual(json.loads(cred.read_text())["refreshToken"], "new")
            with patch.object(portal, "CRED_FILE", cred), patch.object(portal, "_http", return_value=(400, {}, {})):
                with self.assertRaises(portal.PortalAuthError):
                    portal.id_token(portal.credentials())


class WeeksFilesRecordings(unittest.TestCase):
    def test_week_labels_files_and_recordings(self):
        self.assertEqual(monitor.week_of("Week 2 - Gates and Circuits"), "Week 2")
        self.assertEqual(monitor.week_of("Assessments - info"), "Assessments")
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            acts = [{"id": 1, "name": "Week 1 slides", "type": "resource", "section_id": 10}]
            pdf = Path(d) / "slides.pdf"
            pdf.write_bytes(b"%PDF")
            def rj(cmd, timeout_seconds=120):
                if cmd[:3] == ["moodle", "units", "show"]:
                    return {"sections": [{"id": 10, "name": "Week 1 - Intro"}, {"id": 11, "name": "Week 2 - Logic"}]}
                if cmd[:2] == ["moodle", "units"]:
                    return [{"id": 2002, "code": "ABC1002 - October"}]
                if cmd[:2] == ["moodle", "download"]:
                    self.assertIn("Week 2", cmd[cmd.index("--to") + 1])
                    return {"files": [{"file_path": str(pdf)}], "skipped": []}
                return {"activities": acts}
            monitor.FILE_QUEUE.clear()
            with patch.object(monitor, "run_json", rj), patch.object(monitor, "FILES_DIR", Path(d) / "files"):
                monitor.check_materials({"materials_minutes": 0}, st, "https://m")
                acts += [{"id": 2, "name": "Lecture 2 notes", "type": "resource", "section_id": 11},
                         {"id": 3, "name": "Week 2 Lecture Recording", "type": "url", "section_id": 11}]
                lines = monitor.check_materials({"materials_minutes": 0}, st, "https://m")
            self.assertEqual(len(lines), 1)
            self.assertIn("🎬", lines[0]); self.assertIn("Week 2 · 新录播", lines[0])
            [(caption, files, _)] = monitor.FILE_QUEUE
            self.assertIn("Week 2 · 新内容", caption); self.assertIn("#ABC1002 #Week2", caption)
            self.assertEqual(files, [pdf])
            sent = []
            with patch.object(monitor, "telegram_send_document", lambda p, c: sent.append((p, c))):
                monitor.flush_files(False)
            self.assertEqual(sent[0][0], pdf)
            self.assertEqual(json.loads(st.flag("moodle:unit_ids")[0]), {"2002": "ABC1002"})


class Submissions(unittest.TestCase):
    def test_status_cached_and_shown(self):
        with tempfile.TemporaryDirectory() as d:
            st = state(d)
            now = int(datetime.now(TZ).timestamp())
            due = [{"id": 7, "activity_id": 70, "name": "AT2", "type": "assign", "unit_code": "ABC1002 - x", "due_at": now + 30 * 3600}]
            calls = []
            def rj(cmd, timeout_seconds=120):
                if cmd[:2] == ["moodle", "due"]:
                    return due
                if cmd[:3] == ["moodle", "activities", "show"]:
                    calls.append(cmd)
                    return {"item": {"type": "assign", "submission_state": "draft", "submission_status": "Draft (not submitted)"}}
                return []
            cfg = {"keepalive": False, "news": False, "grades": False, "materials": False, "reminder_hours": [3]}
            with patch.object(monitor, "run_json", rj):
                monitor.check_moodle(cfg, st, TZ)
                monitor.check_moodle(cfg, st, TZ)
            self.assertEqual(len(calls), 1)  # cached for an hour
            [item] = [x for x in digest.deadlines(st, TZ) if x["title"] == "AT2"]
            self.assertFalse(item["done"])
            self.assertIn("草稿", item["note"])
            text = digest.task_block([item], datetime.now(TZ), monitor.esc, "t", "e")
            self.assertIn("⚠️ 只保存了草稿", text)
            st.put("moodle:subs", "7", {"done": True, "status": "", "at": now})
            [item] = [x for x in digest.deadlines(st, TZ) if x["title"] == "AT2"]
            self.assertTrue(item["done"])


if __name__ == "__main__":
    unittest.main()
