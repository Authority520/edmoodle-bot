"""Server health (TLS certificate expiry, disk, memory) and login health checks."""

from __future__ import annotations

import json
import shutil
import socket
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from i18n import t


def cert_days_left(host: str, port: int = 443) -> float:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=15) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
    expires = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    return (expires - datetime.now(timezone.utc)).total_seconds() / 86400


def meminfo() -> dict[str, int]:
    out = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        out[key] = int(value.split()[0]) // 1024  # MB
    return out


def server_status(cfg: dict) -> list[tuple[str, str, bool]]:
    """[(name, text, ok)] for each check."""
    rows = []
    for host in cfg.get("domains", []):
        try:
            days = cert_days_left(host)
            rows.append((f"cert:{host}", t(f"{host} 证书剩 {days:.0f} 天", f"{host} certificate: {days:.0f} days left"), days >= cfg.get("cert_days", 14)))
        except Exception as exc:
            rows.append((f"cert:{host}", t(f"{host} HTTPS 检查失败（{type(exc).__name__}）", f"{host} HTTPS check failed ({type(exc).__name__})"), False))
    du = shutil.disk_usage("/")
    pct = du.used / du.total * 100
    rows.append(("disk", t(f"硬盘已用 {pct:.0f}%（剩 {du.free / 2**30:.1f} GB）", f"Disk {pct:.0f}% used ({du.free / 2**30:.1f} GB free)"), pct < cfg.get("disk_pct", 85)))
    mem = meminfo()
    avail = mem.get("MemAvailable", 0)
    rows.append(("mem", t(f"可用内存 {avail} MB", f"{avail} MB memory available"), avail >= cfg.get("mem_mb", 200)))
    swap_total, swap_free = mem.get("SwapTotal", 0), mem.get("SwapFree", 0)
    if swap_total:
        used = (swap_total - swap_free) / swap_total * 100
        rows.append(("swap", t(f"交换区已用 {used:.0f}%", f"Swap {used:.0f}% used"), used < cfg.get("swap_pct", 70)))
    return rows


def check_server(cfg: dict, state, esc: Callable) -> list[str]:
    """Alert when a check turns bad (repeat every `repeat_hours`), note when it recovers."""
    lines = []
    for name, text, ok in server_status(cfg):
        flag = f"health:{name}"
        prev = state.flag(flag)
        if not ok:
            if prev is None or time.time() - prev[1] > cfg.get("repeat_hours", 12) * 3600:
                lines.append(t("🖥 <b>服务器预警</b> ", "🖥 <b>Server warning</b> ") + esc(text))
                state.set_flag(flag, "bad")
        elif prev is not None:
            lines.append(t("🖥 已恢复：", "🖥 Recovered: ") + esc(text))
            state.clear_flag(flag)
    return lines


def EXPIRED() -> str:
    return t("已过期", "expired")


def login_status(run_json: Callable) -> list[tuple[str, bool, str]]:
    """[(service, ok, detail)] — cheap read-only probes of each login."""
    out = []
    try:
        st = run_json(["moodle", "auth", "status", "--json"], timeout_seconds=60)
        alive = bool(st.get("session_alive")) if isinstance(st, dict) else False
        left = st.get("session_time_remaining_seconds") if isinstance(st, dict) else None
        out.append(("Moodle", alive, t(f"剩 {int(left) // 3600} 小时", f"{int(left) // 3600} h left") if alive and left else ("" if alive else EXPIRED())))
    except Exception as exc:
        out.append(("Moodle", False, type(exc).__name__))
    try:
        st = run_json(["edstem", "auth", "status", "--json"], timeout_seconds=60)
        out.append(("Ed", bool(st.get("authenticated")) if isinstance(st, dict) else False, ""))
    except Exception as exc:
        out.append(("Ed", False, type(exc).__name__))
    try:
        import ontrack
        if ontrack.credentials():
            ontrack.api_get("projects")
            exp = ontrack.refresh_expiry()
            days = (exp - datetime.now(timezone.utc)).total_seconds() / 86400 if exp else None
            out.append(("OnTrack", True, t(f"剩 {days:.1f} 天", f"{days:.1f} days left") if days is not None else ""))
        else:
            out.append(("OnTrack", False, t("未登录", "not signed in")))
    except Exception as exc:
        out.append(("OnTrack", False, EXPIRED() if "Auth" in type(exc).__name__ else type(exc).__name__))
    try:  # student portal (exam timetable): only shown once it has been set up
        import portal
        if portal.credentials():
            portal.id_token(portal.credentials())
            out.append(("Portal", True, ""))
    except Exception as exc:
        out.append(("Portal", False, EXPIRED() if "Auth" in type(exc).__name__ else type(exc).__name__))
    return out


# how to sign in again, per service
FIX = {"Moodle": "scripts/moodle-login.sh", "Ed": "edstem auth login", "OnTrack": "/okta | scripts/ontrack-login.sh",
       "Portal": "scripts/portal-login.sh"}
RENEWABLE = {"Moodle", "OnTrack", "Portal"}  # covered by the optional Chrome renew extension (renew/)


def service_name(name: str) -> str:
    return t("学生门户", "Student portal") if name == "Portal" else name


def login_line(status: list[tuple[str, bool, str]], esc: Callable) -> str:
    parts = [f"{'✅' if ok else '⚠️'} {esc(service_name(name))}{(' · ' + esc(detail)) if detail else ''}" for name, ok, detail in status]
    line = t("🔐 <b>登录状态</b>\n", "🔐 <b>Logins</b>\n") + "\n".join(parts)
    bad = [name for name, ok, _ in status if not ok and name in FIX]
    if bad:
        line += t("\n\n需要重新登录：", "\n\nSign in again: ") + t("，", ", ").join(
            f"{esc(service_name(b))} <code>{esc(FIX[b])}</code>" for b in bad)
        if any(b in RENEWABLE for b in bad):
            line += t("\n<i>装了 Chrome 续期扩展的话，在 Chrome 里重新登录对应网站，几分钟内会自动续上。</i>",
                      "\n<i>With the Chrome renew extension, just sign in to that site in Chrome; the server picks it up within minutes.</i>")
    return line
