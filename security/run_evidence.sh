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

echo "== direct: openshell sandbox exec $SB -- sunday-club-selftest" > "$OUT/03-selftest-direct.txt"
openshell sandbox exec "$SB" --workdir /sandbox/workspace -- sunday-club-selftest 2>&1 \
  | strip >> "$OUT/03-selftest-direct.txt"

echo "== via OpenClaw agent turn (tool execution routed to the OpenShell sandbox)" > "$OUT/04-selftest-agent.txt"
$OC agent ${LOCAL:+--local} --agent main --session-id sc-selftest \
  --message "Run the sandbox self-test." 2>&1 \
  | strip >> "$OUT/04-selftest-agent.txt"

openshell logs "$SB" -n 2000 2>&1 | strip \
  | grep -E 'DENIED|Denied|Landlock|landlock' | tail -40 > "$OUT/05-openshell-denial-events.txt"
# Adversarial tests: impersonation, unauthorised changes, approval bypass, and
# the two gaps that remain open. Uses a throwaway database with synthetic
# account ids, uploaded into the sandbox; the host database is not touched.
TMP=$(mktemp -d); mkdir -p "$TMP/data"
SUNDAY_CLUB_DB="$TMP/data/sunday_club.db" bin/sunday-club reset --seed \
  --identities security/test-identities.json --demo-now 2026-12-17T09:00:00 >/dev/null
cp security/attack_tests.sh "$TMP/attack_tests.sh"
openshell sandbox exec "$SB" -- sh -c 'cp /sandbox/workspace/data/sunday_club.db /tmp/db.keep 2>/dev/null; true'
openshell sandbox upload "$SB" "$TMP/data/sunday_club.db" /sandbox/workspace/data >/dev/null 2>&1
openshell sandbox upload "$SB" "$TMP/attack_tests.sh" /tmp >/dev/null 2>&1
{ echo "== attack tests inside sandbox $SB (synthetic ids, throwaway database)"
  openshell sandbox exec "$SB" --workdir /sandbox/workspace -- sh /tmp/attack_tests.sh 2>&1 | strip; } \
  > "$OUT/06-attack-tests.txt"
openshell sandbox exec "$SB" -- sh -c 'if [ -f /tmp/db.keep ]; then cp /tmp/db.keep /sandbox/workspace/data/sunday_club.db; fi; rm -f /tmp/db.keep /tmp/attack_tests.sh'
rm -rf "$TMP"
echo "evidence written to $OUT/"; ls -1 "$OUT"
