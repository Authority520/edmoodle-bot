#!/usr/bin/env bash
# Interactive: paste the MoodleSession cookie from your browser (not echoed).
# Chrome: open your Moodle site -> F12 -> Application -> Cookies ->
#         your Moodle host -> copy the value of "MoodleSession".
set -euo pipefail
. "${MONASH_MONITOR_HOME:-$HOME/monash-monitor}/app/scripts/env.sh"
moodle auth login --paste
moodle auth status --json
