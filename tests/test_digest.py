import _src  # noqa: F401  (puts src/ on sys.path)
import json, tempfile, time, unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import monitor, digest

TZ = ZoneInfo("Asia/Kuala_Lumpur")

def make_state(d):
    st = monitor.State(Path(d) / "s.db")
    now = datetime.now(TZ)
    st.put("moodle:due", "9", {"id": 9, "name": "Quiz <1>", "type": "quiz", "activity_id": 77,
                              "unit_code": "ABC1003 - Oct", "due_at": int(time.time()) + 20 * 3600})
    st.put("moodle:due", "10", {"id": 10, "name": "Far away", "type": "assign", "activity_id": 78,
                               "unit_code": "ABC1003 - Oct", "due_at": int(time.time()) + 5 * 86400})
    st.put("ed:lessons:1001", "55", {"id": 55, "title": "Week 2 lesson", "dueAt": (now + timedelta(hours=30)).isoformat()})
    st.set_flag("ed:unit_codes", '{"1001": "ABC1001"}')
    st.commit()
    return st

class Tests(unittest.TestCase):
    def test_daily(self):
        with tempfile.TemporaryDirectory() as d:
            st = make_state(d)
            text = digest.briefing("daily", st, TZ, monitor.esc)
            self.assertIn("早报", text); self.assertNotIn("签到", text)
            self.assertIn("Quiz &lt;1&gt;", text); self.assertIn("🔴", text)
            self.assertIn("Week 2 lesson", text); self.assertNotIn("Far away", text)
            self.assertLess(text.index("未完成"), text.index("Quiz"))
            # finished Moodle task (not in fresh list) moves to the 已完成 group
            text2 = digest.briefing("daily", st, TZ, monitor.esc, live_due=[])
            self.assertIn("已完成 1 项", text2)
            self.assertLess(text2.index("已完成"), text2.index("Quiz"))
            self.assertLess(text2.index("未完成"), text2.index("Week 2 lesson"))
            self.assertLess(text2.index("Week 2 lesson"), text2.index("已完成"))

    def test_weekly(self):
        with tempfile.TemporaryDirectory() as d:
            st = make_state(d)
            text = digest.briefing("weekly", st, TZ, monitor.esc)
            self.assertIn("Quiz &lt;1&gt;", text); self.assertIn("Far away", text)

    def test_ics_valid(self):
        try:
            import icalendar
        except ImportError:
            icalendar = None
        with tempfile.TemporaryDirectory() as d:
            st = make_state(d)
            now = datetime.now(TZ)
            st.put("portal:exams", "e1", {"id": "e1", "unit": "ABC1002", "kind": "Final exam", "location": "Hall A, Seat 12",
                                          "start": (now + timedelta(days=10)).isoformat(),
                                          "end": (now + timedelta(days=10, hours=2)).isoformat()})
            ics = digest.build_ics(st, TZ)
            self.assertEqual(ics.count("BEGIN:VEVENT"), 4)  # 2 Moodle tasks, 1 Ed lesson, 1 exam
            self.assertEqual(ics.count("BEGIN:VEVENT"), ics.count("END:VEVENT"))
            self.assertIn("LOCATION:Hall A\\, Seat 12", ics)
            if icalendar:
                cal = icalendar.Calendar.from_ical(ics)
                exam = [e for e in cal.walk("VEVENT") if "ABC1002" in str(e["SUMMARY"])][0]
                self.assertEqual((exam.decoded("DTEND") - exam.decoded("DTSTART")).seconds, 7200)
            self.assertTrue(all(len(l.encode()) <= 75 for l in ics.split("\r\n")))
            p = Path(d) / "x.ics"
            self.assertTrue(digest.write_ics(p, ics)); self.assertFalse(digest.write_ics(p, ics))

if __name__ == "__main__":
    unittest.main()


class NewFeatures(unittest.TestCase):
    def test_lessons_and_grades_in_weekly(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            st = make_state(d)
            now = datetime.now(TZ)
            st.put("ed:lessons:1003", "1", {"id": 1, "title": "Week 1 Workshop", "status": "attempted",
                                             "availableAt": (now - timedelta(days=9)).isoformat()})
            st.put("ed:lessons:1003", "2", {"id": 2, "title": "Lesson 2.4", "status": "unattempted",
                                             "availableAt": (now - timedelta(days=1)).isoformat()})
            st.put("ed:lessons:1003", "3", {"id": 3, "title": "Done one", "status": "completed",
                                             "availableAt": (now - timedelta(days=9)).isoformat()})
            st.put("ed:lessons:1003", "4", {"id": 4, "title": "Future", "status": "unattempted",
                                             "availableAt": (now + timedelta(days=3)).isoformat()})
            st.set_flag("ed:unit_codes", '{"1001": "ABC1001", "1003": "ABC1003"}')
            st.put("moodle:grades", "a", {"unit": "ABC1003", "name": "Week 1 Pre-reading Quiz", "grade": "9.80", "range": "0–10"})
            st.put("moodle:grades", "b", {"unit": "ABC1004", "name": "Week 1 Pre-reading Quiz", "grade": "6.00", "range": "0–10"})
            st.put("moodle:grades", "c", {"unit": "ABC1004", "name": "Week 2 Pre-reading Quiz", "grade": "-", "range": "0–10"})
            st.commit()
            daily = digest.briefing("daily", st, TZ, monitor.esc)
            self.assertIn("ABC1003 2 个", daily); self.assertIn("开放超过一周", daily)
            self.assertNotIn("Future", daily); self.assertNotIn("Done one", daily)
            weekly = digest.briefing("weekly", st, TZ, monitor.esc)
            self.assertIn("<b>ABC1003</b>  <b>98.0%</b>", weekly); self.assertIn("<b>ABC1004</b>  <b>60.0%</b>", weekly)
            self.assertIn("WAM 估算 <b>79.0</b>", weekly)
            self.assertNotIn("出勤", weekly)

    def test_weighted(self):
        with tempfile.TemporaryDirectory() as d:
            st = monitor.State(Path(d) / "s.db")
            st.put("moodle:grades", "a", {"unit": "ABC1003", "name": "Week 1 Pre-reading Quiz", "grade": "10", "range": "0–10"})
            st.put("moodle:grades", "b", {"unit": "ABC1003", "name": "Assignment 1", "grade": "15", "range": "0–20"})
            units, wam = digest.grade_summary(st, {"ABC1003": {"pre-reading quiz": 10, "Assignment 1": 30}})
            self.assertAlmostEqual(units[0]["mark"], (10 * 100 + 30 * 75) / 40)
            self.assertIn("40%", units[0]["basis"])


class Dedupe(unittest.TestCase):
    def test_same_activity_listed_twice_shows_once(self):
        with tempfile.TemporaryDirectory() as d:
            st = make_state(d)
            row = st.get("moodle:due", "9")[1]
            st.put("moodle:due", "99", {**row, "id": 99})
            names = [x["title"] for x in digest.deadlines(st, TZ)]
            self.assertEqual(names.count("Quiz <1>"), 1)


class RealGrades(unittest.TestCase):
    """Formative quizzes / completion ticks must not pass for marks."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        st = self.st = monitor.State(Path(self.tmp.name) / "s.db")
        st.set_flag("moodle:unit_ids", json.dumps({"1": "ABC1003", "2": "MPU1001"}))
        for i, n in enumerate(["Assessment 1 (Weight: 20%)", "Assessment 2 (Weight: 15%)",
                               "Assessment 3 (Weight: 25%)", "Assessment 4 (Weight: 30%)"]):
            st.put("moodle:materials:1", str(i), {"name": n})
        st.put("moodle:materials:2", "a", {"name": "Group Project (40%)"})
        rows = [("ABC1002", "Assignment 1 Part 3 In-class test (Weight: 7%)", "5.60", "0–7"),
                ("ABC1002", "Assignment 1 Part 3 Practice Quiz (not assessed)", "7.50", "0–8"),
                ("ABC1004", "Assignment 1 Part 1: Progress Check Quiz (0.5%)", "8.00", "0–10"),
                ("ABC1004", "Week 1 Pre-reading Quiz", "6.00", "0–10")]
        rows += [("ABC1003", f"Week {w} Pre-reading Quiz", "10.00", "0–10") for w in range(1, 6)]
        rows += [("MPU1001", f"Module {k}", "1.00", "0–1") for k in range(15)]
        for i, (u, n, g, r) in enumerate(rows):
            st.put("moodle:grades", str(i), {"unit": u, "name": n, "grade": g, "range": r})

    def tearDown(self):
        self.tmp.cleanup()

    def test_marks_and_wam(self):
        units, wam = digest.grade_summary(self.st, {})
        by = {u["unit"]: u for u in units}
        self.assertAlmostEqual(by["ABC1002"]["mark"], 80.0)   # practice quiz left out
        self.assertAlmostEqual(by["ABC1004"]["mark"], 80.0)             # only the 0.5% item counts
        self.assertIn("0.5%", by["ABC1004"]["basis"])
        self.assertIsNone(by["ABC1003"]["mark"])                        # pre-reading quizzes are not weighted
        self.assertIsNone(by["MPU1001"]["mark"])                        # completion ticks are not marks
        self.assertAlmostEqual(wam, 80.0)                               # weighted marks only, MPU excluded
        text = bot_grades(self.st)
        self.assertIn("<b>ABC1003</b>  —", text)
        self.assertNotIn("100.0%", text)
        self.assertIn("MPU 课不计入 WAM", text)

    def test_config_weight_counts_the_quizzes_once(self):
        units, _ = digest.grade_summary(self.st, {"ABC1003": {"pre-reading quiz": 10}})
        abc1003 = {u["unit"]: u for u in units}["ABC1003"]
        self.assertAlmostEqual(abc1003["mark"], 100.0)
        [o] = [o for o in digest.pass_outlook(self.st, {"ABC1003": {"pre-reading quiz": 10}}) if o["unit"] == "ABC1003"]
        self.assertAlmostEqual(o["graded_weight"], 10.0)

    def test_small_weights_are_not_shown_as_zero(self):
        [o] = [o for o in digest.pass_outlook(self.st, {}) if o["unit"] == "ABC1004"]
        line = digest.fmt_outlook(o, monitor.esc)
        self.assertIn("/ 0.5 分", line)
        self.assertEqual(digest.num(0.45), "0.45"); self.assertEqual(digest.num(12.0), "12")

    def test_exact_name_and_fragment_do_not_double_count(self):
        units, _ = digest.grade_summary(self.st, {"ABC1002": {"in-class test": 7}})
        abc1002 = {u["unit"]: u for u in units}["ABC1002"]
        self.assertAlmostEqual(abc1002["covered"], 7.0)


def bot_grades(st):
    import bot
    return bot.cmd_grades({"moodle": {"grade_weights": {}}}, TZ, st)


class ParentTotals(unittest.TestCase):
    def test_assignment_total_not_counted_twice(self):
        named = {"assignment 1: topic a (10%)": 10.0,
                 "assignment 1 part 1: quiz (1%)": 1.0,
                 "assignment 1 part 2: written submission (5%)": 5.0,
                 "assigment 1 part 3: interview (4%)": 4.0,          # a typo in the name still matches
                 "mid-semester test (15%)": 15.0,
                 "assignment 2: topic b (25%)": 25.0}
        kept = digest._drop_parent_totals(named)
        self.assertNotIn("assignment 1: topic a (10%)", kept)
        self.assertAlmostEqual(sum(kept.values()), 50.0)
        self.assertIn("assignment 2: topic b (25%)", kept)  # no parts: kept

    def test_parts_that_do_not_add_up_keep_the_total(self):
        named = {"assignment 1 (10%)": 10.0, "assignment 1 part 1 (2%)": 2.0}
        self.assertEqual(digest._drop_parent_totals(named), named)


class QuizShare(unittest.TestCase):
    def test_five_of_twelve_quizzes_carry_five_twelfths(self):
        with tempfile.TemporaryDirectory() as d:
            st = monitor.State(Path(d) / "s.db")
            st.set_flag("moodle:unit_ids", json.dumps({"1": "ABC1003"}))
            for w in range(1, 13):
                st.put("moodle:materials:1", str(w), {"name": f"Week {w} Pre-reading Quiz"})
            for w in range(1, 6):
                st.put("moodle:grades", str(w), {"unit": "ABC1003", "name": f"Week {w} Pre-reading Quiz",
                                                  "grade": "9" if w == 4 else "10", "range": "0–10"})
            weights = {"ABC1003": {"pre-reading quiz": 10}}
            [o] = digest.pass_outlook(st, weights)
            self.assertAlmostEqual(o["graded_weight"], 10 * 5 / 12)
            self.assertAlmostEqual(o["earned"], 10 * 5 / 12 * 0.98)
            units, _ = digest.grade_summary(st, weights)
            self.assertAlmostEqual(units[0]["mark"], 98.0)
            self.assertIn("4.17%", units[0]["basis"])


class Layout(unittest.TestCase):
    def test_deadlines_grouped_by_day_and_done_folded(self):
        now = datetime(2026, 11, 26, 12, tzinfo=TZ)
        items = [{"when": datetime(2026, 11, 30, 23, 55, tzinfo=TZ), "unit": "ABC1003", "title": "Quiz 6", "url": None, "done": False},
                 {"when": datetime(2026, 11, 30, 20, 0, tzinfo=TZ), "unit": "ABC1004", "title": "Q&amp;A Session", "url": None, "done": False},
                 {"when": datetime(2026, 11, 27, 23, 55, tzinfo=TZ), "unit": "ABC1003", "title": "Assessment 1", "url": None, "done": True}]
        text = digest.task_block(items, now, monitor.esc, "⏰ <b>截止</b>", "无")
        self.assertEqual(text.count("周一 11/30 · 剩 4 天"), 1)          # one heading per day
        self.assertIn("<code>20:00</code> <b>ABC1004</b> Q&amp;A Session", text)  # not Q&amp;amp;A
        self.assertIn("<blockquote expandable>✅ <b>已完成 1 项</b>", text)
        self.assertLess(text.index("20:00"), text.index("23:55"))

    def test_day_label(self):
        today = datetime(2026, 11, 26).date()
        self.assertEqual(digest.day_label(today, today), "周四 11/26 · 今天")
        self.assertTrue(digest.day_label(datetime(2026, 11, 25).date(), today).endswith("已逾期"))
