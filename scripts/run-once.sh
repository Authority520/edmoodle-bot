#!/usr/bin/env bash
# Manual run with the same environment as the systemd service. Extra args are passed through (e.g. --dry-run).
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
. "$ROOT/app/scripts/env.sh"
[ -f "$ROOT/secrets/telegram.env" ] && { set -a; . "$ROOT/secrets/telegram.env"; set +a; }
exec python3 "$ROOT/app/src/monitor.py" --config "$ROOT/config/config.json" --database "$ROOT/data/state.sqlite3" "$@"
