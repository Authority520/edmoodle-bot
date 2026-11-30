#!/usr/bin/env bash
# Interactive: stores the Telegram bot token, your chat id and your username in secrets/telegram.env (0600).
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"; ENV_FILE="$ROOT/secrets/telegram.env"
mkdir -p "$ROOT/secrets"; chmod 700 "$ROOT/secrets"
read -rsp "粘贴 Telegram Bot Token（不会显示）: " TOKEN; echo
# keep only the token itself: web terminals may add paste markers / stray text
TOKEN="$(printf %s "$TOKEN" | grep -oE "[0-9]{6,}:[A-Za-z0-9_-]{30,}" | head -1 || true)"
[[ "$TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || { echo "Token 格式不对"; exit 1; }
echo "现在在 Telegram 里私聊你的机器人，发任意一条消息（例如 /start），然后按回车…"; read -r _; sleep 2

# The URL holds the token: give it to curl on stdin (-K -) so it never shows up in `ps` for other users.
# Only private chats count; the newest one wins. Prints "chat_id<TAB>username<TAB>name".
FOUND="$(printf 'url = "https://api.telegram.org/bot%s/getUpdates"\n' "$TOKEN" | curl -fsS -K - | python3 -c '
import json, sys
msgs = [u["message"] for u in json.load(sys.stdin).get("result", []) if "message" in u]
msgs = [m for m in msgs if (m.get("chat") or {}).get("type") == "private"]
if msgs:
    m = msgs[-1]
    who = m.get("from") or {}
    name = " ".join(x for x in (who.get("first_name"), who.get("last_name")) if x)
    print("\t".join([str(m["chat"]["id"]), who.get("username") or "", name]))
' || true)"

CHAT_ID=""; USERNAME=""; NAME=""
if [[ -n "$FOUND" ]]; then
  IFS=$'\t' read -r CHAT_ID USERNAME NAME <<<"$FOUND"
  read -rp "找到私聊：${NAME:-?}${USERNAME:+（@$USERNAME）}，chat id $CHAT_ID。是你吗？[y/N] " OK
  [[ "$OK" =~ ^[Yy] ]] || { CHAT_ID=""; USERNAME=""; }
fi
if [[ -z "$CHAT_ID" ]]; then read -rp "请手动输入你的 chat id: " CHAT_ID; fi
[[ "$CHAT_ID" =~ ^[0-9]+$ ]] || { echo "chat id 应该是一串数字"; exit 1; }

umask 077
printf 'TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\nTELEGRAM_ALLOWED_USERNAME=%s\n' "$TOKEN" "$CHAT_ID" "$USERNAME" > "$ENV_FILE"
chmod 600 "$ENV_FILE"
set -a; . "$ENV_FILE"; set +a
. "$ROOT/app/scripts/env.sh"
python3 "$ROOT/app/src/monitor.py" --config "$ROOT/config/config.json" --database "$ROOT/data/state.sqlite3" --test-telegram
echo "已保存到 $ENV_FILE（chat id: $CHAT_ID${USERNAME:+，只接受 @$USERNAME}）"
