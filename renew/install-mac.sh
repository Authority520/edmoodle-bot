#!/usr/bin/env bash
# Install (or update) the login-renewal agent on a Mac.
#   install-mac.sh <server-host> [server-user] [ssh-port]
# Copies the agent and the Chrome extension to ~/Library/Application Support/MonashRenew
# (launchd may not read ~/Documents), creates the SSH key ~/.ssh/monash_renew and a local token
# on first run, records the server's host key, and (re)starts the launchd agent. At the end it
# prints the line to add to the server's ~/.ssh/authorized_keys.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Library/Application Support/MonashRenew"
EXT="$APP/extension"
PORT=47321
LABEL="io.github.edmoodle-bot.renew"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
KEY="$HOME/.ssh/monash_renew"

HOST="${1:-}"
USER_NAME="${2:-ubuntu}"
SSH_PORT="${3:-22}"
[ -n "$HOST" ] || { echo "usage: install-mac.sh <server-host> [server-user] [ssh-port]"; exit 1; }

mkdir -p "$EXT" "$HOME/Library/LaunchAgents"
chmod 700 "$APP"
cp "$SRC/renew_agent.py" "$APP/renew_agent.py"
cp "$SRC"/extension/manifest.json "$SRC"/extension/*.js "$SRC"/extension/*.html "$EXT/"
rm -rf "$EXT/_locales" && cp -R "$SRC/extension/_locales" "$EXT/_locales"  # the extension's texts (en, zh_CN)

if [ ! -f "$KEY" ]; then
  mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
  ssh-keygen -q -t ed25519 -f "$KEY" -N "" -C "monash-renew"
fi

# The agent connects with StrictHostKeyChecking=yes, so it needs the server's host key on file.
if [ ! -s "$APP/known_hosts" ]; then
  ssh-keyscan -p "$SSH_PORT" -t ed25519 "$HOST" 2>/dev/null > "$APP/known_hosts" || true
  [ -s "$APP/known_hosts" ] || { echo "Could not read the server's host key (ssh-keyscan $HOST)."; exit 1; }
  echo "Server host key recorded. Compare this fingerprint with the server's"
  echo "  (on the server: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub):"
  ssh-keygen -lf "$APP/known_hosts"
fi

/usr/bin/python3 - "$APP" "$HOST" "$USER_NAME" "$SSH_PORT" "$PORT" "$KEY" <<'PY'
import json, os, secrets, sys
app, host, user, ssh_port, port, key = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
cfg_path = os.path.join(app, "config.json")
try:
    cfg = json.load(open(cfg_path))
except Exception:
    cfg = {}
cfg.update(host=host, user=user, port=ssh_port, key=key, listen_port=port)
cfg.setdefault("token", secrets.token_hex(24))
for path, data in ((cfg_path, cfg), (os.path.join(app, "extension", "agent.json"), {"port": port, "token": cfg["token"]})):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
PY

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>$APP/renew_agent.py</string>
    <string>serve</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StandardErrorPath</key><string>$APP/launchd.err</string>
</dict>
</plist>
EOF

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo
echo "Installed: $APP"
echo "Chrome: chrome://extensions → Developer mode → Load unpacked → $EXT"
echo
echo "Add this line to ~/.ssh/authorized_keys of $USER_NAME on the server (adjust the path if your"
echo "MONASH_MONITOR_HOME is not ~/monash-monitor). The key can then run renew-recv.sh and nothing else:"
echo
echo "restrict,command=\"/home/$USER_NAME/monash-monitor/app/scripts/renew-recv.sh\" $(cat "$KEY.pub")"
