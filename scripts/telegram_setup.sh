#!/usr/bin/env bash
# Connect the Sunday Club agent to one Telegram group with approved accounts.
# Needs: TELEGRAM_BOT_TOKEN in the environment (never in a file in this repo)
# and config/channel-identities.json (see the .example.json next to it).
set -euo pipefail
. "$(dirname "$0")/env.sh"
cd "$REPO"
IDS=config/channel-identities.json
[ -n "${TELEGRAM_BOT_TOKEN:-}" ] || { echo "TELEGRAM_BOT_TOKEN (or TELEGRAM_API_KEY) is not set" >&2; exit 1; }
[ -f "$IDS" ] || { echo "missing $IDS (copy the example and fill in numeric ids)" >&2; exit 1; }
python3 - "$IDS" <<'PY' | $OC config patch --stdin 2>&1 | clean | tail -1
import json, sys
cfg = json.load(open(sys.argv[1]))
ids = cfg["identities"]
owner = [k for k, v in ids.items() if v == "sam"]
assert len(owner) == 1, "exactly one account must map to the owner, sam"
print(json.dumps({
  "channels": {"telegram": {
    "enabled": True,
    # Private beta. DMs are admitted to the Gateway so that an unlisted account can be
    # told it is a private beta; the sunday-club-identity plugin (before_dispatch) then
    # refuses every account that is not in the identities file, before any model or
    # tool runs. This script falls back to a hard allowlist if that hook is not loaded.
    "dmPolicy": "open", "allowFrom": ["*"],
    "groupPolicy": "allowlist", "groupAllowFrom": sorted(ids),
    # No group until one is listed: direct messages with the owner only.
    **({"groups": {str(cfg["group_chat_id"]): {"requireMention": False}}}
       if cfg.get("group_chat_id") else {}),
  }},
  # Deliver the agent's final text as the chat reply (the sandboxed tool policy
  # has no message tool, so "message_tool" mode would keep replies private).
  "messages": {"visibleReplies": "automatic", "groupChat": {"visibleReplies": "automatic"}},
  # Slash commands and directives: the host only.
  "commands": {"allowFrom": {"telegram": owner}},
  "bindings": [{"agentId": "main", "match": {"channel": "telegram", "accountId": "default"}}],
}))
PY
# Operator-side plugin: attaches the Gateway-verified sender to every tool call.
$OC plugins inspect sunday-club-identity --json >/dev/null 2>&1 \
  || $OC plugins install --link ./plugins/sunday-club-identity --force --accept-capabilities 2>&1 | clean | tail -1
$OC plugins enable sunday-club-identity 2>&1 | clean | tail -1
echo '{"plugins":{"entries":{"sunday-club-identity":{"enabled":true,"hooks":{"allowConversationAccess":true},"config":{"repoRoot":"'"$REPO"'"}}}}}' \
  | $OC config patch --stdin 2>&1 | clean | tail -1
# Fail closed: without the admission hook, open DMs would let anyone reach the model.
if $OC plugins inspect sunday-club-identity --runtime --json 2>/dev/null | grep -q '"before_dispatch"'; then
  echo "private-beta gate: before_dispatch hook registered"
else
  echo "private-beta gate NOT registered: reverting to a hard DM allowlist (unlisted accounts get no reply)" >&2
  python3 -c "import json,sys;print(json.dumps({'channels':{'telegram':{'dmPolicy':'allowlist','allowFrom':sorted(json.load(open(sys.argv[1]))['identities'])}}}))" "$IDS" \
    | $OC config patch --stdin 2>&1 | clean | tail -1
fi
$OC config validate | clean | tail -1
DEMO_NOW="${DEMO_NOW:-2026-12-17T09:00:00}"
# DEMO_CREW=1: the host may have the synthetic guests "reply" in the chat (labelled
# simulated; invitations are then written to the outbox and reach nobody). Off by default.
sc reset --seed --identities "$IDS" --demo-now "$DEMO_NOW" ${DEMO_CREW:+--demo-crew} | grep -E 'identity_mode|channel_identities|demo_crew'
echo "next: WITH_OPENCLAW_GATEWAY=1 scripts/start_services.sh ; $OC channels status --probe"
