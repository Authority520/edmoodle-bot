#!/usr/bin/env bash
# Save your Monash Okta browser session so the OnTrack login can renew itself
# (same thing as sending /okta to the bot).
# In Chrome (signed in): open https://monashuni.okta.com → DevTools → Network → reload →
# click the first request → Request Headers → copy the whole `cookie` value.
# This session can open any Monash app — it stays in a file only your server user can read.
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
source "$ROOT/app/scripts/env.sh"
mkdir -p "$ROOT/secrets"; chmod 700 "$ROOT/secrets"
read -r -s -p "monashuni.okta.com cookie header (input hidden): " cookie; echo
cookie="$(printf %s "$cookie" | tr -d '\r\n')"
[ -n "$cookie" ] || { echo "Nothing pasted."; exit 1; }
umask 077
printf '%s\n' "$cookie" > "$ROOT/secrets/okta.cookie"
chmod 600 "$ROOT/secrets/okta.cookie"
cd "$ROOT/app/src"
if python3 -c 'import ontrack; ontrack.renew_from_okta(); ontrack.access_token(force=True); ontrack.api_get("projects"); print("OK: OnTrack login renewed via Okta.")'; then
  :
else
  echo "Okta did not accept this session. Make sure you copied the cookie header from a signed-in monashuni.okta.com page."
fi
