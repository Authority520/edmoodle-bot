"""The renew extension and agent: both languages complete, and the installer ships the translations."""
import _src  # noqa: F401  (puts src/ on sys.path)
import io, json, re, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "renew/extension"
CJK = re.compile(r"[　-〿一-鿿＀-￯]")
sys.path.insert(0, str(ROOT / "renew"))
import renew_agent  # noqa: E402


def messages(locale):
    return json.loads((EXT / "_locales" / locale / "messages.json").read_text(encoding="utf-8"))


class ExtensionLocales(unittest.TestCase):
    def test_both_locales_have_every_key_used(self):
        en, zh = messages("en"), messages("zh_CN")
        self.assertEqual(set(en), set(zh))
        used = set()
        for f in ("popup.js", "background.js"):
            src = (EXT / f).read_text(encoding="utf-8")
            used |= set(re.findall(r'(?:\bT|getMessage)\("([A-Za-z]+)"', src))
        manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
        used |= set(re.findall(r"__MSG_(\w+)__", json.dumps(manifest)))
        self.assertTrue(used)
        self.assertEqual(used - set(en), set(), "keys used but not translated")
        self.assertEqual(manifest["default_locale"], "en")
        for key in en:  # placeholders must match so $COUNT$ works in both
            self.assertEqual(en[key].get("placeholders"), zh[key].get("placeholders"), key)

    def test_no_hard_coded_chinese_outside_zh_locale(self):
        for f in ("popup.js", "popup.html", "background.js", "portal.js", "manifest.json"):
            self.assertIsNone(CJK.search((EXT / f).read_text(encoding="utf-8")), f)
        for v in messages("en").values():
            self.assertIsNone(CJK.search(v["message"]), v["message"])
        self.assertTrue(all(CJK.search(v["message"]) or v["message"] == "Moodle" for v in messages("zh_CN").values()))

    def test_installer_copies_the_translations(self):
        self.assertIn('cp -R "$SRC/extension/_locales"', (ROOT / "renew/install-mac.sh").read_text())


class AgentStatus(unittest.TestCase):
    def run_status(self, argv, env_lang="en_US.UTF-8", cfg=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "state.json").write_text(json.dumps({"okta": {"at": 1793245425, "action": "installed",
                                                              "installed_at": 1793245425, "msg": ""}}))
            if cfg is not None:
                (d / "config.json").write_text(json.dumps(cfg))
            with patch.object(renew_agent, "STATE", d / "state.json"), patch.object(renew_agent, "CONFIG", d / "config.json"), \
                 patch.dict("os.environ", {"LANG": env_lang, "LC_ALL": ""}), patch("sys.stdout", new_callable=io.StringIO) as out:
                renew_agent.status(argv)
            return out.getvalue()

    def test_languages(self):
        en = self.run_status([])
        self.assertIn("Okta (OnTrack): ", en); self.assertIn("never pushed", en); self.assertIn("last renewed", en)
        self.assertIsNone(CJK.search(en))
        self.assertIn("学生门户：还没推送过", self.run_status([], env_lang="zh_CN.UTF-8"))
        self.assertIn("还没推送过", self.run_status([], cfg={"language": "zh-CN"}))
        self.assertIn("never pushed", self.run_status(["--lang", "en"], env_lang="zh_CN.UTF-8"))


if __name__ == "__main__":
    unittest.main()
