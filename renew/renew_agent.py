#!/usr/bin/env python3
"""Mac-side relay: renew extension (in Chrome) → this agent → server (SSH, restricted key).

Listens on 127.0.0.1 only. The extension POSTs {"kind", "value", "reason"} to /push with the
shared token from config.json; the agent forwards it to the server's renew_recv.py, which
installs the login only when the server's own one has stopped working.

  renew_agent.py serve          run the listener (launchd keeps it running)
  renew_agent.py status         print what happened last for each kind
                                (Chinese or English: --lang zh-CN|en, else "language" in config.json, else $LANG)

Config and state live in ~/Library/Application Support/MonashRenew/. Login values are never
written to disk or to the log; only a short hash is kept to notice when a value changed.
Standard library only (system Python 3.9).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(os.environ.get("MONASH_RENEW_HOME") or Path.home() / "Library/Application Support/MonashRenew")
CONFIG = HOME / "config.json"
STATE = HOME / "state.json"
LOG = HOME / "agent.log"
KINDS = ("okta", "moodle", "portal")
MAX_BYTES = 16384
RECHECK = 30 * 60         # server fine and value unchanged: ask again after this (lets it notice a dead session)
CHANGED_GAP = 10 * 60     # server fine and value changed: no need to hurry
RETRY_SAME = 5 * 60       # last push failed and value unchanged: same value will fail again for a while
RETRY_NEW = 60            # last push failed and value changed (e.g. just signed in): try almost at once
LOCK = threading.Lock()


def now() -> int:
    return int(time.time())


def log(msg: str) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    try:
        if LOG.stat().st_size > 512_000:
            LOG.replace(LOG.with_suffix(".log.1"))
    except OSError:
        pass


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(STATE)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def forward(cfg: dict, kind: str, value: str) -> dict:
    cmd = ["ssh", "-i", os.path.expanduser(cfg["key"]), "-p", str(cfg.get("port", 22)),
           "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=10",
           "-o", "ServerAliveInterval=10", "-o", "StrictHostKeyChecking=yes",
           # quoted: ssh splits this option on spaces, and the path has one ("Application Support")
           "-o", f'UserKnownHostsFile="{HOME / "known_hosts"}"', "-o", "LogLevel=ERROR",
           f"{cfg.get('user', 'ubuntu')}@{cfg['host']}", kind]
    try:
        done = subprocess.run(cmd, input=value, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"ok": False, "action": "error", "msg": "server did not answer in 120 s"}
    line = (done.stdout or "").strip().splitlines()[-1:] or [""]
    try:
        out = json.loads(line[0])
        return out if isinstance(out, dict) else {"ok": False, "action": "error", "msg": "bad reply"}
    except ValueError:
        err = (done.stderr or done.stdout or f"ssh exit {done.returncode}").strip()
        return {"ok": False, "action": "error", "msg": err[:200]}


def handle_push(cfg: dict, kind: str, value: str, reason: str) -> dict:
    fp, t = fingerprint(value), now()
    with LOCK:
        state = load(STATE, {})
        last = state.get(kind) or {}
        age, same = t - last.get("sent", 0), fp == last.get("fp")
        wait = (RECHECK if same else CHANGED_GAP) if last.get("ok") else (RETRY_SAME if same else RETRY_NEW)
        if reason == "manual":  # the 立即检查 button in the extension
            wait = RETRY_NEW
        if age < wait:
            log(f"{kind} {reason} -> skipped (checked {age // 60} min ago)")
            return {"ok": True, "action": "skipped", "msg": f"checked {age // 60} min ago"}
        state[kind] = {**last, "sent": t}  # reserve the slot before the slow SSH call
        save_state(state)
    out = forward(cfg, kind, value)
    with LOCK:
        state = load(STATE, {})
        state[kind] = {"sent": t, "fp": fp, "reason": reason, "action": out.get("action"),
                       "ok": bool(out.get("ok")), "msg": str(out.get("msg", ""))[:200], "at": now()}
        if out.get("action") == "installed":
            state[kind]["installed_at"] = now()
        elif last.get("installed_at"):
            state[kind]["installed_at"] = last["installed_at"]
        save_state(state)
    log(f"{kind} {reason} -> {out.get('action')} {str(out.get('msg', ''))[:120]}")
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "MonashRenew/1"

    def log_message(self, fmt, *args):  # keep request lines (and anything in them) out of the log
        pass

    def _reply(self, code: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorised(self) -> bool:
        origin = self.headers.get("Origin") or ""
        if origin and not origin.startswith("chrome-extension://"):
            return False  # a web page can never talk to the agent
        token = self.headers.get("X-Renew-Token") or ""
        return hmac.compare_digest(token, self.server.cfg["token"])

    def do_OPTIONS(self):
        self._reply(403, {"ok": False})

    def do_GET(self):
        if self.path != "/status" or not self._authorised():
            return self._reply(403, {"ok": False})
        state = load(STATE, {})
        self._reply(200, {"ok": True, "now": now(), "kinds": {k: state.get(k) for k in KINDS}})

    def do_POST(self):
        if self.path != "/push" or not self._authorised():
            return self._reply(403, {"ok": False})
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BYTES + 512:
            return self._reply(413, {"ok": False, "msg": "too large"})
        try:
            body = json.loads(self.rfile.read(length))
            kind, value = body["kind"], body["value"]
            reason = str(body.get("reason") or "push")[:20]
        except Exception:
            return self._reply(400, {"ok": False, "msg": "bad request"})
        if kind not in KINDS or not isinstance(value, str) or not value.strip() or len(value) > MAX_BYTES:
            return self._reply(400, {"ok": False, "msg": "bad kind or value"})
        self._reply(200, handle_push(self.server.cfg, kind, value, reason))


def serve() -> int:
    cfg = load(CONFIG, None)
    if not cfg or not all(cfg.get(k) for k in ("host", "key", "token", "listen_port")):
        log("config.json missing or incomplete")
        return 1
    httpd = ThreadingHTTPServer(("127.0.0.1", int(cfg["listen_port"])), Handler)
    httpd.cfg = cfg
    log(f"listening on 127.0.0.1:{cfg['listen_port']}")
    httpd.serve_forever()
    return 0


def language(argv: list[str]) -> str:
    """--lang zh-CN|en, else "language" in config.json, else $LANG / $LC_ALL (zh… → Chinese, otherwise English)."""
    if "--lang" in argv and argv.index("--lang") + 1 < len(argv):
        code = argv[argv.index("--lang") + 1]
    else:
        code = (load(CONFIG, {}) or {}).get("language") or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    return "zh-CN" if str(code).lower().startswith("zh") else "en"


STATUS_TEXT = {
    "zh-CN": {"okta": "Okta（OnTrack）", "moodle": "Moodle", "portal": "学生门户", "never": "还没推送过",
              "colon": "：", "renewed": "（上次自动续期 {}）"},
    "en": {"okta": "Okta (OnTrack)", "moodle": "Moodle", "portal": "Student portal", "never": "never pushed",
           "colon": ": ", "renewed": " (last renewed {})"},
}


def status(argv: list[str] | None = None) -> int:
    state = load(STATE, {})
    text = STATUS_TEXT[language(argv or [])]
    for k in KINDS:
        s = state.get(k)
        if not s:
            print(f"{text[k]}{text['colon']}{text['never']}")
            continue
        when = datetime.fromtimestamp(s.get("at") or s.get("sent")).strftime("%m-%d %H:%M")
        line = f"{text[k]}{text['colon']}{when} {s.get('action')}"
        if s.get("installed_at"):
            line += text["renewed"].format(f"{datetime.fromtimestamp(s['installed_at']):%m-%d %H:%M}")
        if s.get("msg") and s.get("action") not in ("kept",):
            line += f" — {s['msg']}"
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(serve() if sys.argv[1:2] == ["serve"] else status(sys.argv[1:]))
