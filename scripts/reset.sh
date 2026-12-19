#!/usr/bin/env bash
# One command to return the demo to its seeded starting state.
# The fixture tee times are dated 19-30 Dec 2026, so by default the tool's
# clock is pinned to Thursday 17 Dec 2026, 9:00 am PT, and every tool result
# says so. DEMO_NOW=real uses the real clock instead.
set -euo pipefail
. "$(dirname "$0")/env.sh"
DEMO_NOW="${DEMO_NOW:-2026-12-17T09:00:00}"
if [ "$DEMO_NOW" = real ]; then sc reset --seed; else sc reset --seed --demo-now "$DEMO_NOW"; fi
