# Shared PATH / PYTHONPATH for the monitor and its helper scripts (sourced by every script in scripts/).
ROOT="${MONASH_MONITOR_HOME:-$HOME/monash-monitor}"
export MONASH_MONITOR_HOME="$ROOT"
# Node.js from a local nvm install under $ROOT/runtime, if there is one (otherwise the system node is used)
NODE_BIN="$( (ls -d "$ROOT"/runtime/nvm/versions/node/*/bin 2>/dev/null || true) | sort -V | tail -1)"
# bin/ first: provides a file-backed secret-tool for moodle-cli on a headless server
export PATH="$ROOT/app/bin:${NODE_BIN:+$NODE_BIN:}$ROOT/venv/bin:$PATH"
export PYTHONPATH="$ROOT/app/src${PYTHONPATH:+:$PYTHONPATH}"
