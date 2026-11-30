#!/usr/bin/env bash
# Save the Monash student portal login (for the exam timetable). Run on the server.
#
# 1. In Chrome, sign in at https://home.student.monash
# 2. Press F12 (Mac: Cmd+Option+J) → Console, paste this line and press Enter:
#
#    copy(JSON.stringify([localStorage,sessionStorage].flatMap(s=>Object.keys(s).filter(k=>k.startsWith("firebase:authUser:")).map(k=>JSON.parse(s.getItem(k)))).map(u=>({apiKey:u.apiKey,refreshToken:u.stsTokenManager.refreshToken,uid:u.uid}))[0]))
#
#    (it copies a short JSON to the clipboard; nothing is sent anywhere)
# 3. Run this script and paste it at the prompt (input is hidden).
set -euo pipefail
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
. "$ROOT/app/scripts/env.sh"
umask 077
mkdir -p "$ROOT/secrets"
echo "粘贴从学生门户复制的 JSON（输入不显示），回车："
IFS= read -rs RAW
echo
cd "$ROOT/app/src"
printf "%s" "$RAW" | python3 -c '
import json, sys, portal
try:
    d = json.loads(sys.stdin.read())
except Exception:
    sys.exit("不是有效的 JSON：请重新在门户控制台运行那行命令再复制")
if not isinstance(d, dict) or not all(d.get(k) for k in ("apiKey", "refreshToken", "uid")):
    sys.exit("没找到登录信息：确认已在 home.student.monash 登录，并在那个页面的控制台运行")
portal._save(d)
body = portal.fetch_events(d)
try:
    n = len(portal.parse_exams(body))
    print(f"✓ 学生门户已连接，读到 {n} 场考试")
except portal.ExamsUnavailable:
    print("✓ 学生门户已连接（考试表暂未发布，发布后会自动推送）")
' 
