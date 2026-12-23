#!/usr/bin/env bash
# For containers and cloud sessions without systemd: start Docker (if it is not
# running), the OpenShell gateway, and optionally the OpenClaw Gateway.
# On a normal workstation the OpenShell installer's service does this for you.
set -euo pipefail
. "$(dirname "$0")/env.sh"
LOGS="${LOG_DIR:-${TMPDIR:-/tmp}/sunday-club-logs}"; mkdir -p "$LOGS"

if ! docker info >/dev/null 2>&1; then
  echo "== starting dockerd"; (nohup dockerd >"$LOGS/dockerd.log" 2>&1 &); sleep 8
fi
if ! openshell status 2>/dev/null | grep -q Connected; then
  echo "== starting the OpenShell gateway"
  export OPENSHELL_LOCAL_TLS_DIR="$HOME/.local/state/openshell/tls"
  mkdir -p "$HOME/.local/state/openshell/gateway"
  [ -d "$OPENSHELL_LOCAL_TLS_DIR" ] || openshell-gateway generate-certs \
    --output-dir "$OPENSHELL_LOCAL_TLS_DIR" --server-san host.openshell.internal >/dev/null 2>&1
  (STATE_DIRECTORY="$HOME/.local/state/openshell/gateway" nohup openshell-gateway \
     >"$LOGS/openshell-gateway.log" 2>&1 &)
  for _ in $(seq 1 60); do
    grep -q 'Gateway listener bound' "$LOGS/openshell-gateway.log" 2>/dev/null && break
    (exec 3<>/dev/tcp/127.0.0.1/17670) 2>/dev/null && break     # listening, whatever it logged
    sleep 2
  done
  # Register it with the CLI. Harmless if it is already registered.
  openshell gateway add https://127.0.0.1:17670 --local --name openshell >/dev/null 2>&1 || true
fi
openshell status 2>&1 | sed -n 3,7p || true
openshell status 2>/dev/null | grep -q Connected \
  || echo "WARNING: OpenShell gateway is not connected; see $LOGS/openshell-gateway.log" >&2
if [ "${WITH_OPENCLAW_GATEWAY:-0}" = "1" ] && ! $OC gateway status 2>/dev/null | grep -q 'Connectivity check: ok'; then
  echo "== starting the OpenClaw Gateway (needed for scheduled automations)"
  (nohup $OC gateway run >"$LOGS/openclaw-gateway.log" 2>&1 &); sleep 20
  for _ in $(seq 1 12); do $OC gateway status 2>/dev/null | grep -q 'Connectivity check: ok' && break; sleep 10; done
  $OC gateway status 2>/dev/null | clean | grep -E 'Connectivity|Listening' \
    || echo "WARNING: OpenClaw Gateway is not answering yet; see $LOGS/openclaw-gateway.log" >&2
fi
echo "logs: $LOGS"
