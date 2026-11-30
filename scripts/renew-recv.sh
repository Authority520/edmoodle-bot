#!/usr/bin/env bash
# Forced command for the renew agent's SSH key (see README, "Automatic login renewal"). The client
# names the kind of login (okta | moodle | portal) as its command and sends the value on stdin;
# anything else is refused by renew_recv.py. Same environment as the monitor, so Telegram notices work.
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
. "$ROOT/app/scripts/env.sh"
[ -f "$ROOT/secrets/telegram.env" ] && { set -a; . "$ROOT/secrets/telegram.env"; set +a; }
kind="${SSH_ORIGINAL_COMMAND:-}"
[[ "$kind" =~ ^(okta|moodle|portal)$ ]] || kind="invalid"
export RENEW_KIND="$kind"
exec python3 "$ROOT/app/src/renew_recv.py"
