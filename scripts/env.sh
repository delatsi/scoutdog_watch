# Source this: `. scripts/env.sh`. Shared settings for every script.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export REPO
export OPENCLAW_PROFILE_NAME="${OPENCLAW_PROFILE_NAME:-sundayclub}"
OC="openclaw --profile $OPENCLAW_PROFILE_NAME"
export OC
# Hosted sandboxes that inject the key at the network layer have no real key in
# the environment; OpenClaw still needs the variable to be non-empty.
export REQUESTY_API_KEY="${REQUESTY_API_KEY:-proxy-injected}"
export OPENSHELL_TELEMETRY_ENABLED="${OPENSHELL_TELEMETRY_ENABLED:-false}"
SANDBOX_IMAGE="sunday-club-sandbox:0.2"
export PATH="$REPO/bin:$PATH"
sc() { "$REPO/bin/sunday-club" "$@"; }
clean() { sed -e 's/\x1b\[[0-9;]*m//g' | grep -v -e 'agent-proxy' -e 'agent-db' -e '\[memory\]' \
  -e 'project-memory' -e 'no token usage' -e 'telemetry' -e 'README.md for per-tool' \
  -e 'allowed officially serves' -e '\[trajectory\]' -e 'agents/agent-command' -e 'provider-transport-fetch' \
  -e 'provider-error' -e 'agent/embedded' -e 'model-fallback' -e 'Deprecation' -e 'trace-deprecation' \
  -e 'config/billing-route' -e 'service state and config paths' || true; }
# The bot token may be stored under either name; OpenClaw reads TELEGRAM_BOT_TOKEN.
if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_API_KEY:-}" ]; then
  export TELEGRAM_BOT_TOKEN="$TELEGRAM_API_KEY"
fi
