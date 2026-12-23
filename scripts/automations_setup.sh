#!/usr/bin/env bash
# Create the two scheduled jobs if they do not exist (needs the Gateway running).
# Weekly discovery is delivered to the host's Telegram; the briefing is kept in-session.
set -euo pipefail
. "$(dirname "$0")/env.sh"; cd "$REPO"
OWNER=$(python3 -c "import json;d=json.load(open('config/channel-identities.json'))['identities'];print(next(k for k,v in d.items() if v=='sam'))")
have() { local l; l=$($OC automations list 2>/dev/null) || true; grep -q "$1" <<<"$l"; }
have sunday-club-deal-disc || $OC automations add --name sunday-club-deal-discovery \
  --cron "0 9 * * 3" --tz America/Los_Angeles --session isolated --agent main \
  --message "Scheduled run: send the owner this weekend's golf recommendation." \
  --announce --channel telegram --to "$OWNER" >/dev/null
have sunday-club-brief || $OC automations add --name sunday-club-brief \
  --cron "0 18 * * 4" --tz America/Los_Angeles --session isolated --agent main \
  --message "Scheduled run: prepare the weekly Sunday Club briefing." >/dev/null
$OC automations list 2>/dev/null | clean | grep sunday-club | cut -c38-130
