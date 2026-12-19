#!/usr/bin/env bash
# One-time setup: configures an isolated OpenClaw profile for The Sunday Club
# with OpenShell as the sandbox backend. Idempotent. Tested with OpenClaw
# 2026.12.14 (Node 24) and OpenShell 0.1.11 on Ubuntu 24.04 with Docker.
set -euo pipefail
. "$(dirname "$0")/env.sh"
cd "$REPO"

need() { command -v "$1" >/dev/null || { echo "missing: $1 ($2)" >&2; exit 1; }; }
need python3 "3.11+"
need openclaw "npm install -g openclaw@2026.12.14 (needs Node >= 24.16)"
need openshell "https://github.com/ai-openshell/openshell/releases/tag/v0.1.11"
need docker "Docker Engine 28+"
need ssh "openssh-client"
openshell status >/dev/null 2>&1 || { echo "OpenShell gateway is not reachable; start it and run: openshell gateway add https://127.0.0.1:17670 --local --name openshell" >&2; exit 1; }

echo "== building sandbox image $SANDBOX_IMAGE (tool code baked in read-only)"
docker build -q -t "$SANDBOX_IMAGE" -f security/Dockerfile.sandbox .

echo "== installing the OpenShell sandbox plugin"
$OC plugins inspect openshell --json >/dev/null 2>&1 \
  || $OC plugins install npm:@openclaw/openshell-sandbox@2026.12.14 2>&1 | clean | tail -2

echo "== writing OpenClaw config (profile: $OPENCLAW_PROFILE_NAME)"
sed -e "s|__REPO__|$REPO|g" config/openclaw.patch.json5 | $OC config patch --stdin 2>&1 | clean | tail -1
if [ -n "${MODEL_BASE_URL:-}" ]; then   # e.g. the optional scripts/model_retry_proxy.py
  $OC config set models.providers.requesty.baseUrl "$MODEL_BASE_URL" 2>&1 | clean | tail -1
fi
$OC config validate | clean | tail -1

echo "== seeding synthetic state"
scripts/reset.sh >/dev/null
$OC skills list 2>/dev/null | clean | grep -E 'openclaw-workspace' | awk -F'│' '{print "   skill:" $3 $2}'
echo "setup complete. Next: scripts/smoke.sh, then scripts/agent_demo.sh"
