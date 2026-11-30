#!/usr/bin/env bash
# Save the OnTrack login for the monitor (read-only use).
# In the signed-in OnTrack tab: DevTools → Application → Cookies →
# https://ontrack.infotech.monash.edu → copy the Value of `refresh_token`
# (and `username`). The monitor exchanges it for short-lived access tokens itself.
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
source "$ROOT/app/scripts/env.sh"
mkdir -p "$ROOT/secrets"; chmod 700 "$ROOT/secrets"
read -r -p "OnTrack username (cookie 'username', e.g. abcd0001): " user
read -r -s -p "OnTrack refresh_token cookie value (input hidden): " refresh; echo
read -r -p "refresh_token 'Expires / Max-Age' (ISO time shown in DevTools, Enter to skip): " expires
refresh="$(printf %s "$refresh" | tr -d '[:space:]')"
user="$(printf %s "$user" | tr -d '[:space:]')"
[ -n "$user" ] && [ -n "$refresh" ] || { echo "Both are required."; exit 1; }
umask 077
printf 'ONTRACK_USERNAME=%s\nONTRACK_REFRESH=%s\n' "$user" "$refresh" > "$ROOT/secrets/ontrack.env"
chmod 600 "$ROOT/secrets/ontrack.env"
rm -f "$ROOT/secrets/ontrack.access.json"
if [ -n "${expires// /}" ]; then printf '%s\n' "$expires" > "$ROOT/secrets/ontrack.refresh_expiry"; else rm -f "$ROOT/secrets/ontrack.refresh_expiry"; fi
cd "$ROOT/app/src"
if python3 -c 'import ontrack; a = ontrack.access_token(force=True); ontrack.api_get("projects"); import time; print("OK: OnTrack sign-in works (access token valid %d min)." % ((a["expiry"] - time.time()) // 60))'; then
  :
else
  echo "OnTrack rejected this refresh_token. Re-copy the cookie value and try again."
fi
