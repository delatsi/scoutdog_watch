#!/usr/bin/env bash
# Offline unit tests (no OpenClaw, no network).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m unittest discover -s tests -t . "$@"
# Private-beta admission logic (needs Node 22.18+; skipped when node is absent).
N=$(command -v node || echo /opt/node24/bin/node); [ -x "$N" ] && "$N" tests/gate_test.mjs || echo "gate tests skipped: node not found"
