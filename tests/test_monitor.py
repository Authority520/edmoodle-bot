import _src  # noqa: F401  (puts src/ on sys.path)
import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import monitor

UNITS = [{"id": 1001, "code": "ABC1001 - Semester 1 2026", "status": "active"}]
def T(i, title, typ="question"):
    return {"id": i, "number": i % 100, "title": title, "type": typ, "category": "General", "courseId": 1001}

class Fake:
    def __init__(self): self.threads=[T(1,"a")]; self.due=[]; self.grades=[{"course_name":"ABC1001","items":[{"name":"A1","grade":"-"}]}]
    def __call__(self, cmd, timeout_seconds=120):
        monitor.validate_command(cmd)
        j=" ".join(cmd)
        if j.startswith("edstem units"): return UNITS
        if "threads list" in j: return self.threads
        if "lessons list" in j: return []
        if "auth keepalive" in j: return {"ok": True}
        if j.startswith("moodle due"): return {"items": self.due, "total": len(self.due)}
        if j.startswith("moodle news"): return []
        if "grades" in j: return self.grades
        if j.startswith("moodle units"): return []
        if "activities show" in j: return {"item": {"type": "quiz", "completion": 0}}
        raise AssertionError(j)

class Tests(unittest.TestCase):
    def test_rejects_mutation(self):
        for c in (["edstem","slides","submit","1","--json"], ["moodle","submit","x","--json"], ["rm","-rf","--json"], ["edstem","units"]):
            with self.assertRaises(ValueError): monitor.validate_command(c)

    def test_flow(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); cfg=d/"c.json"; cfg.write_text('{"codes":{"enabled":false},"calendar":{"enabled":false},"health":{"enabled":false},"ontrack":{"enabled":false},"exams":{"enabled":false}}'); db=d/"s.db"
            fake=Fake(); sent=[]
            with patch.object(monitor,"run_json",fake), patch.object(monitor,"telegram_send",sent.append):
                self.assertEqual(monitor.monitor(cfg,db),0)
                self.assertEqual(len(sent),1); self.assertIn("已上线",sent[0])
                self.assertEqual(monitor.monitor(cfg,db),0); self.assertEqual(len(sent),1)
                fake.threads=[T(2,"<new> & thread","announcement")]+fake.threads
                fake.due=[{"id":9,"name":"Quiz 1","type":"quiz","activity_id":5,"unit_code":"ABC1001","due_at":int(time.time())+3600*20}]
                fake.grades[0]["items"][0]["grade"]="18.00"
                monitor.monitor(cfg,db)
                msg=sent[-1]
                self.assertIn("&lt;new&gt; &amp; thread",msg); self.assertIn("📢",msg)
                self.assertIn("新任务",msg); self.assertIn("还剩 ",msg); self.assertIn("18.00",msg)
                self.assertIn("discussion/2",msg)
                n=len(sent); monitor.monitor(cfg,db); self.assertEqual(len(sent),n)  # no repeats

    def test_auth_alert_throttled(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); cfg=d/"c.json"; cfg.write_text('{"ed":{"enabled":false},"calendar":{"enabled":false},"health":{"enabled":false},"ontrack":{"enabled":false},"exams":{"enabled":false}}'); db=d/"s.db"; sent=[]
            def boom(cmd, timeout_seconds=120): raise monitor.AuthFailure("x")
            with patch.object(monitor,"run_json",boom), patch.object(monitor,"telegram_send",sent.append):
                self.assertEqual(monitor.monitor(cfg,db),1); self.assertEqual(monitor.monitor(cfg,db),1)
            self.assertEqual(sum("moodle-login.sh" in s for s in sent),1)
            self.assertEqual(sum(s.count("moodle-login.sh") for s in sent),1)  # the codes check doesn't repeat it

if __name__=="__main__": unittest.main()
