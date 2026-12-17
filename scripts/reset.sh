#!/usr/bin/env bash
# One command to return the demo to its seeded starting state.
set -euo pipefail
. "$(dirname "$0")/env.sh"
sc reset --seed
