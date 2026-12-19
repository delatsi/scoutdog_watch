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
    # Only the owner may DM the bot; only the listed accounts are heard in the group.
    "dmPolicy": "allowlist", "allowFrom": owner,
    "groupPolicy": "allowlist", "groupAllowFrom": sorted(ids),
    # No group until one is listed: direct messages with the owner only.
    **({"groups": {str(cfg["group_chat_id"]): {"requireMention": False}}}
       if cfg.get("group_chat_id") else {}),
  }},
  # Deliver the agent's final text as the chat reply (the sandboxed tool policy
  # has no message tool, so "message_tool" mode would keep replies private).
  "messages": {"visibleReplies": "automatic", "groupChat": {"visibleReplies": "automatic"}},
  "bindings": [{"agentId": "main", "match": {"channel": "telegram", "accountId": "default"}}],
}))
PY
# Operator-side plugin: attaches the Gateway-verified sender to every tool call.
$OC plugins inspect sunday-club-identity --json >/dev/null 2>&1 \
  || $OC plugins install --link ./plugins/sunday-club-identity --force --accept-capabilities 2>&1 | clean | tail -1
$OC plugins enable sunday-club-identity 2>&1 | clean | tail -1
echo '{"plugins":{"entries":{"sunday-club-identity":{"enabled":true,"hooks":{"allowConversationAccess":true}}}}}' \
  | $OC config patch --stdin 2>&1 | clean | tail -1
$OC config validate | clean | tail -1
DEMO_NOW="${DEMO_NOW:-2026-12-17T09:00:00}"
sc reset --seed --identities "$IDS" --demo-now "$DEMO_NOW" | grep -E 'identity_mode|channel_identities'
echo "next: WITH_OPENCLAW_GATEWAY=1 scripts/start_services.sh ; $OC channels status --probe"
