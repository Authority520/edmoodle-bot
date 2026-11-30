"""Images attached to Ed / Moodle posts, downloaded so they can be sent to Telegram as an album."""

from __future__ import annotations

import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) monash-monitor"
MOODLE_IMAGE_RE = re.compile(r"\[image\]\s*(https?://.+?)(?=\[image\]|\s|$)")
MAX_IMAGE_BYTES = 9_500_000

# Host whose images need the Moodle session cookie (set from config moodle.base_url by monitor.py)
MOODLE_HOST = "learning.monash.edu"

_IMAGE_CACHE: dict[str, bytes | None] = {}
_MOODLE_COOKIE: list[str] = []


def moodle_post_images(text: str) -> list[str]:
    """Image URLs that moodle-cli renders as '[image] https://…' in a post body."""
    return MOODLE_IMAGE_RE.findall(text or "")


def moodle_cookie() -> str | None:
    """MoodleSession cookie from moodle-cli's encrypted cache (see moodle_session.mjs)."""
    if not _MOODLE_COOKIE:
        script = Path(__file__).resolve().parent / "moodle_session.mjs"
        try:
            out = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=30, check=True)
            _MOODLE_COOKIE.append(out.stdout.strip())
        except Exception as exc:
            print(f"WARN moodle cookie: {type(exc).__name__}", file=sys.stderr)
            _MOODLE_COOKIE.append("")
    return _MOODLE_COOKIE[0] or None


def fetch_image(url: str) -> bytes | None:
    """Download an image once per run; Moodle-hosted files (pluginfile.php) use the Moodle session."""
    if url in _IMAGE_CACHE:
        return _IMAGE_CACHE[url]
    data = None
    if url.startswith("https://"):
        headers = {"User-Agent": UA}
        if urllib.parse.urlparse(url).hostname == MOODLE_HOST:  # never send the cookie to any other host
            cookie = moodle_cookie()
            if cookie:
                headers["Cookie"] = cookie
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
                ctype = resp.headers.get("Content-Type", "")
                body = resp.read(MAX_IMAGE_BYTES)
            data = body if ctype.startswith("image/") else None
        except Exception as exc:
            print(f"WARN image {url[:60]}: {type(exc).__name__}", file=sys.stderr)
    _IMAGE_CACHE[url] = data
    return data
