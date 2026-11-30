import _src  # noqa: F401  (puts src/ on sys.path)
import io, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import ontrack
import renew_recv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "renew"))
import renew_agent  # noqa: E402


class OktaFresher(unittest.TestCase):
    """renew_recv.okta(): keep the server session only while it outlasts the pushed one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name) / "okta.cookie"
        self.sent = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_okta(self, pushed_exp, server_exp, server_on_file=True, value="DT=new; idx=new-session-value-7890123; JSESSIONID=NEW"):
        if server_on_file:
            self.target.write_text("DT=old; idx=old-session-value-123456; JSESSIONID=OLD\n")
        def fake_session(header, *a, **k):
            exp = pushed_exp if "new-session" in header else server_exp
            return None if exp is None else {"status": "ACTIVE", "expiresAt": exp}
        with patch.object(ontrack, "okta_session", side_effect=fake_session), \
             patch.object(ontrack, "OKTA_COOKIE", self.target), \
             patch.object(ontrack, "_write_secret", lambda p, t: Path(p).write_text(t)), \
             patch.object(ontrack, "renew_from_okta", lambda *a, **k: True), \
             patch.object(ontrack, "access_token", lambda *a, **k: {"token": "t"}), \
             patch.object(ontrack, "api_get", lambda *a, **k: []), \
             patch.object(renew_recv, "notify", self.sent.append):
            return renew_recv.okta(value)

    def test_fresher_push_is_installed(self):
        out = self.run_okta(pushed_exp="2026-11-26T03:00:00Z", server_exp="2026-11-25T20:00:00Z")
        self.assertEqual(out["action"], "installed")
        self.assertIn("new-session", self.target.read_text())
        self.assertTrue(self.sent and "OnTrack 已续期" in self.sent[0])
        self.assertNotIn("签到", self.sent[0])
        self.assertNotIn("new-session", self.sent[0])  # login values never reach Telegram

    def test_same_session_is_kept(self):
        out = self.run_okta(pushed_exp="2026-11-25T20:05:00Z", server_exp="2026-11-25T20:00:00Z")
        self.assertEqual(out["action"], "kept")
        self.assertIn("old-session", self.target.read_text())
        self.assertFalse(self.sent)

    def test_signed_out_push_rejected(self):
        out = self.run_okta(pushed_exp=None, server_exp="2026-11-25T20:00:00Z")
        self.assertEqual(out["action"], "rejected")

    def test_no_server_file_installs(self):
        out = self.run_okta(pushed_exp="2026-11-26T03:00:00Z", server_exp=None, server_on_file=False)
        self.assertEqual(out["action"], "installed")

    def test_garbage_rejected(self):
        self.assertEqual(self.run_okta("x", "y", value="hello")["action"], "rejected")


class MoodlePush(unittest.TestCase):
    def test_alive_server_session_is_kept(self):
        with patch.object(renew_recv, "moodle_cli", return_value=(0, {"session_alive": True})) as cli:
            out = renew_recv.moodle("MoodleSession=abcdef0123456789abcdef")
        self.assertEqual(out["action"], "kept")
        self.assertEqual(cli.call_count, 1)  # never logged in with the pushed value

    def test_dead_session_replaced(self):
        calls, sent = [], []
        answers = iter([(0, {"session_alive": False}), (0, {}), (0, {"session_alive": True})])
        def cli(args, stdin=None):
            calls.append((args, stdin))
            return next(answers)
        with patch.object(renew_recv, "moodle_cli", cli), patch.object(renew_recv, "notify", sent.append):
            out = renew_recv.moodle("foo; MoodleSession=abcdef0123456789abcdef; bar=1")
        self.assertEqual(out["action"], "installed")
        self.assertEqual(calls[1], (["auth", "login", "--paste"], "MoodleSession=abcdef0123456789abcdef\n"))
        self.assertEqual(len(sent), 1)

    def test_not_a_cookie(self):
        self.assertEqual(renew_recv.moodle("nope")["action"], "rejected")


class Main(unittest.TestCase):
    def run_main(self, kind, stdin=b"x"):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(renew_recv, "LOCK", Path(d) / "renew.lock"), patch.object(renew_recv, "LOG", Path(d) / "renew.log"), \
             patch.dict(os.environ, {"RENEW_KIND": kind}), \
             patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin))), \
             patch("sys.stdout", new_callable=io.StringIO) as out:
            renew_recv.main()
            log = (Path(d) / "renew.log").read_text() if (Path(d) / "renew.log").exists() else ""
        return json.loads(out.getvalue()), log

    def test_unknown_kind_refused(self):
        out, _ = self.run_main("attendance")
        self.assertEqual(out["action"], "error")

    def test_value_never_logged(self):
        out, log = self.run_main("moodle", b"MoodleSession=TOPSECRETVALUE")
        self.assertEqual(out["action"], "rejected")  # too short to be a session
        self.assertNotIn("TOPSECRETVALUE", log)

    def test_too_large(self):
        out, _ = self.run_main("okta", b"a" * (renew_recv.MAX_BYTES + 10))
        self.assertEqual(out["action"], "rejected")


class AgentThrottle(unittest.TestCase):
    def test_skips_recent_and_forwards_changed(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(renew_agent, "STATE", Path(d) / "state.json"), patch.object(renew_agent, "LOG", Path(d) / "a.log"), \
             patch.object(renew_agent, "HOME", Path(d)):
            sent = []
            def fwd(cfg, kind, value):
                sent.append(value)
                return {"ok": True, "action": "kept", "msg": ""}
            with patch.object(renew_agent, "forward", fwd):
                self.assertEqual(renew_agent.handle_push({}, "okta", "v1", "heartbeat")["action"], "kept")
                self.assertEqual(renew_agent.handle_push({}, "okta", "v1", "heartbeat")["action"], "skipped")
                self.assertEqual(renew_agent.handle_push({}, "okta", "v1", "manual")["action"], "skipped")  # < 60 s
            self.assertEqual(sent, ["v1"])
            self.assertNotIn("v1", (Path(d) / "state.json").read_text())  # only a fingerprint is stored
            self.assertNotIn("v1", (Path(d) / "a.log").read_text())


if __name__ == "__main__":
    unittest.main()
