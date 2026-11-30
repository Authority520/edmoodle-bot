"""Where the monitor keeps its files.

Everything lives under one directory, `$MONASH_MONITOR_HOME` (default `~/monash-monitor`):

    app/      this repository (code in app/src, scripts in app/scripts)
    config/   config.json
    data/     state.sqlite3
    secrets/  telegram.env, ontrack.env, okta.cookie, portal.json, calendar.token, keyring/ (all 0600)
    files/    Moodle files archived by unit and week
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("MONASH_MONITOR_HOME") or Path.home() / "monash-monitor")
SECRETS = ROOT / "secrets"
CONFIG = ROOT / "config/config.json"
DATABASE = ROOT / "data/state.sqlite3"
FILES = ROOT / "files"
