#!/usr/bin/env bash
# Interactive: stores the Telegram bot token + chat id in secrets/telegram.env (0600).
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"; ENV_FILE="$ROOT/secrets/telegram.env"
mkdir -p "$ROOT/secrets"; chmod 700 "$ROOT/secrets"
read -rsp "粘贴 Telegram Bot Token（不会显示）: " TOKEN; echo
# keep only the token itself: web terminals may add paste markers / stray text
TOKEN="$(printf %s "$TOKEN" | grep -oE "[0-9]{6,}:[A-Za-z0-9_-]{30,}" | head -1)"
[[ "$TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || { echo "Token 格式不对"; exit 1; }
echo "现在在 Telegram 里给你的机器人发送任意一条消息（例如 /start），等 5 秒后按回车…"; read -r _; sleep 2
CHAT_ID="$(curl -fsS "https://api.telegram.org/bot${TOKEN}/getUpdates" | python3 -c '
import json,sys
d=json.load(sys.stdin).get("result",[])
ids=[u[k]["chat"]["id"] for u in d for k in ("message","channel_post","my_chat_member") if k in u]
print(ids[-1] if ids else "")')"
if [[ -z "$CHAT_ID" ]]; then read -rp "没找到消息，请手动输入 chat id: " CHAT_ID; fi
umask 077
printf 'TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\n' "$TOKEN" "$CHAT_ID" > "$ENV_FILE"
chmod 600 "$ENV_FILE"
set -a; . "$ENV_FILE"; set +a
. "$ROOT/app/scripts/env.sh"
python3 "$ROOT/app/src/monitor.py" --config "$ROOT/config/config.json" --database "$ROOT/data/state.sqlite3" --test-telegram
echo "已保存到 $ENV_FILE（chat id: $CHAT_ID）"
