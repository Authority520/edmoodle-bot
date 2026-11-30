import _src  # noqa: F401  (puts src/ on sys.path)
import io, tempfile, unittest, unittest.mock
from contextlib import redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import bot, ontrack

TZ = ZoneInfo("Asia/Kuala_Lumpur")
COOKIE = "DT=abc123; idx=session-value-1234567890; JSESSIONID=XYZ"


class CookieParsing(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(bot.okta_cookie_from("/okta " + COOKIE), COOKIE)
        self.assertEqual(bot.okta_cookie_from("/okta cookie: " + COOKIE), COOKIE)
        self.assertEqual(bot.okta_cookie_from("/okta '" + COOKIE + "'"), COOKIE)
        self.assertEqual(bot.okta_cookie_from("/okta DT=abc123;\nidx=session-value-1234567890; JSESSIONID=XYZ"), COOKIE)
        self.assertEqual(bot.okta_cookie_from("/okta"), "")


class OktaCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.okta = Path(self.tmp.name) / "okta.cookie"
        self.okta.write_text("old=1; older=2\n")
        self.p = patch.object(ontrack, "OKTA_COOKIE", self.okta)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_no_cookie_shows_howto(self):
        self.assertIn("Request Headers", bot.cmd_okta({}, TZ, ""))

    def test_signed_out_cookie_keeps_old_file(self):
        with patch.object(ontrack, "okta_session", return_value=None):
            reply = bot.cmd_okta({}, TZ, COOKIE)
        self.assertIn("无效", reply)
        self.assertEqual(self.okta.read_text(), "old=1; older=2\n")

    def test_good_cookie_saved_and_ontrack_renewed(self):
        with patch.object(ontrack, "okta_session", return_value={"status": "ACTIVE", "expiresAt": "2026-11-14T16:33:38.000Z"}), \
             patch.object(ontrack, "renew_from_okta", return_value=True) as rn, \
             patch.object(ontrack, "access_token"), patch.object(ontrack, "api_get", return_value=[]), \
             patch.object(ontrack, "refresh_expiry", return_value=datetime(2026, 11, 20, 4, tzinfo=timezone.utc)):
            reply = bot.cmd_okta({}, TZ, COOKIE)
        self.assertEqual(self.okta.read_text(), COOKIE + "\n")
        self.assertEqual(oct(self.okta.stat().st_mode & 0o777), "0o600")
        self.assertEqual((self.okta.parent / "okta.cookie.prev").read_text(), "old=1; older=2\n")
        rn.assert_called_once()
        self.assertIn("11/15 00:33", reply)  # Okta expiry shown in local time
        self.assertIn("OnTrack 已续期", reply)
        self.assertNotIn("签到", reply)
        self.assertNotIn("idx", reply)

    def test_ontrack_failure_is_reported(self):
        with patch.object(ontrack, "okta_session", return_value={"status": "ACTIVE", "expiresAt": "x"}), \
             patch.object(ontrack, "renew_from_okta", side_effect=ontrack.OnTrackAuthError("boom")):
            reply = bot.cmd_okta({}, TZ, COOKIE)
        self.assertIn("Okta 登录已更新", reply)
        self.assertIn("OnTrack 续期失败", reply)


class OktaSession(unittest.TestCase):
    def fake(self, body=None, code=None):
        op = unittest.mock.MagicMock()
        if code:
            op.open.side_effect = ontrack.urllib.error.HTTPError("u", code, "x", {}, None)
        else:
            resp = unittest.mock.MagicMock()
            resp.read.return_value = body
            op.open.return_value.__enter__.return_value = resp
        return op

    def test_active_and_inactive(self):
        self.assertEqual(ontrack.okta_session(COOKIE, opener=self.fake(b'{"status":"ACTIVE","expiresAt":"z"}'))["expiresAt"], "z")
        self.assertIsNone(ontrack.okta_session(COOKIE, opener=self.fake(code=404)))
        self.assertIsNone(ontrack.okta_session(COOKIE, opener=self.fake(b'{"status":"MFA_REQUIRED"}')))

    def test_jar_scopes_cookies_to_okta(self):
        jar = ontrack.okta_jar(COOKIE)
        self.assertEqual(sorted(c.name for c in jar), ["DT", "JSESSIONID", "idx"])
        self.assertTrue(all(c.domain == ontrack.OKTA_HOST for c in jar))


class RejectionLog(unittest.TestCase):
    def test_logs_age_without_token(self):
        with tempfile.TemporaryDirectory() as d:
            cred = Path(d) / "ontrack.env"
            cred.write_text("ONTRACK_USERNAME=u\nONTRACK_REFRESH=SECRETVALUE\n")
            resp = unittest.mock.MagicMock()
            resp.read.return_value = b"null"
            resp.headers.get_all.return_value = []
            err = io.StringIO()
            with patch.object(ontrack, "CRED_FILE", cred), patch.object(ontrack, "EXPIRY_FILE", Path(d) / "none"), \
                 patch("urllib.request.urlopen") as op, redirect_stderr(err):
                op.return_value.__enter__.return_value = resp
                with self.assertRaises(ontrack.OnTrackAuthError):
                    ontrack._exchange(ontrack.BASE, 5)
            self.assertIn("rejected 0.0h after it was stored", err.getvalue())
            self.assertNotIn("SECRETVALUE", err.getvalue())


if __name__ == "__main__":
    unittest.main()


class LongReplies(unittest.TestCase):
    def test_split_message(self):
        import bot
        lines = [f"🟢 <b>ABC1001</b> <a href=\"https://x/{i}\">task {i}</a>" for i in range(300)]
        parts = bot.split_message("\n".join(lines))
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(0 < len(p) <= 3900 for p in parts))
        self.assertEqual("\n".join(parts), "\n".join(lines))  # nothing lost, cut only on line breaks
        self.assertEqual(bot.split_message("short"), ["short"])
        self.assertTrue(all(len(p) <= 3900 for p in bot.split_message("x" * 9000)))

    def test_send_chunks_never_sends_empty(self):
        import monitor
        sent = []
        orig = monitor.telegram_send
        monitor.telegram_send = sent.append
        try:
            monitor.send_chunks("", ["y" * 5000], False)
            monitor.send_chunks("", ["a" * 3000, "b" * 3000], False)
        finally:
            monitor.telegram_send = orig
        self.assertTrue(sent and all(s.strip() for s in sent))


class FoldSplit(unittest.TestCase):
    def test_blockquote_never_cut(self):
        import bot
        quote = "<blockquote expandable>head\n" + "\n".join(f"line {i} " + "x" * 40 for i in range(40)) + "</blockquote>"
        text = "\n".join(["a" * 3000, quote, "tail"])
        parts = bot.split_message(text)
        self.assertTrue(all(p.count("<blockquote") == p.count("</blockquote>") for p in parts), [len(p) for p in parts])
        self.assertEqual("\n".join(parts), text)
