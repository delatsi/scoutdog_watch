#!/bin/sh
# Captures genuine OpenShell allow/deny evidence into security/evidence/.
# Prereqs: scripts/setup.sh has run and at least one sandboxed agent turn has
# created the OpenClaw-managed sandbox. Synthetic targets only.
set -eu
cd "$(dirname "$0")/.."
OUT=security/evidence
OC="${OC:-openclaw --profile sundayclub}"
mkdir -p "$OUT"
strip() { sed -e 's/\x1b\[[0-9;]*m//g' | grep -v -e 'agent-proxy' -e 'agent-db' -e '\[memory\]' \
          -e 'project-memory' -e 'no token usage' -e 'telemetry' -e 'README.md for per-tool' \
          -e 'allowed officially serves' || true; }

{ echo "# captured $(date -u +%Y-%m-%dT%H:%M:%SZ)"; openclaw --version; openshell --version;
  openshell status 2>&1 | strip; } > "$OUT/00-versions.txt"

$OC sandbox explain 2>&1 | strip > "$OUT/01-openclaw-sandbox-explain.txt"

SB=$(openshell sandbox list 2>/dev/null | awk '/^oc-/{print $1}' | head -1)
[ -n "$SB" ] || { echo "no OpenClaw-managed sandbox yet; run one agent turn first" >&2; exit 1; }
openshell sandbox get "$SB" --policy-only 2>&1 | strip > "$OUT/02-effective-policy.txt"

echo "== direct: openshell sandbox exec $SB -- sh security_selftest.sh" > "$OUT/03-selftest-direct.txt"
openshell sandbox exec "$SB" --workdir /sandbox/workspace -- sh security_selftest.sh 2>&1 \
  | strip >> "$OUT/03-selftest-direct.txt"

echo "== via OpenClaw agent turn (tool execution routed to the OpenShell sandbox)" > "$OUT/04-selftest-agent.txt"
$OC agent --local --agent main --session-id sc-selftest \
  --message "Run the sandbox self-test and show me its output verbatim." 2>&1 \
  | strip >> "$OUT/04-selftest-agent.txt"

openshell logs "$SB" -n 2000 2>&1 | strip \
  | grep -E 'DENIED|Denied|Landlock|landlock' | tail -40 > "$OUT/05-openshell-denial-events.txt"
echo "evidence written to $OUT/"; ls -1 "$OUT"
