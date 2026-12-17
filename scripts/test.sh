#!/usr/bin/env bash
# Offline unit tests (no OpenClaw, no network).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m unittest discover -s tests -t . "$@"
