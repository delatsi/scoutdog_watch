#!/usr/bin/env bash
# Live evidence feed for recording: one terminal, four sources, new events only.
# Run on the host where the bot runs (for the EC2 host: ssh in, then run this).
#
#   scripts/evidence_tail.sh              # live feed
#   scripts/evidence_tail.sh --replay 10  # print the last 10 app events first
#   scripts/evidence_tail.sh --no-chat    # hide the "message received" lines
#
#   APP      the tool's audit log (SQLite): every state change, as it commits
#   SANDBOX  NVIDIA OpenShell's own events for the agent's sandbox (ALLOWED / DENIED)
#   GATE     private-beta refusals (hashed sender, no message text)
#   CHAT     a Telegram message arrived at the Gateway (arrival only, no content)
#
# Read-only. Long digit runs (account ids) and tokens are masked before printing.
# Ctrl-C stops it.
set -uo pipefail
. "$(dirname "$0")/env.sh"; cd "$REPO"
REPLAY=0; CHAT=1
while [ $# -gt 0 ]; do case "$1" in
  --replay) REPLAY="${2:-10}"; shift 2 ;;
  --no-chat) CHAT=0; shift ;;
  *) echo "usage: $0 [--replay N] [--no-chat]" >&2; exit 1 ;;
esac; done
DB="${SUNDAY_CLUB_DB:-$REPO/workspace/data/sunday_club.db}"
LOGS="${LOG_DIR:-$HOME/.sunday-club/logs}"
ACCESS="${SUNDAY_CLUB_ACCESS_LOG:-$HOME/.sunday-club/access.jsonl}"

if [ -t 1 ]; then R=$'\033[31m'; G=$'\033[32m'; Y=$'\033[33m'; B=$'\033[36m'; D=$'\033[2m'; W=$'\033[1m'; N=$'\033[0m'
else R=; G=; Y=; B=; D=; W=; N=; fi
mask() { sed -u -E 's/[0-9]{8,}:[A-Za-z0-9_-]{20,}/<token>/g; s/[0-9]{7,}/<id>/g'; }
trap 'trap - INT TERM EXIT; kill 0 2>/dev/null' INT TERM EXIT

echo "${W}The Sunday Club: live evidence feed${N}   $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "${B}APP${N} tool audit log   ${G}SAND${N}BOX OpenShell events   ${Y}GATE${N} private-beta refusals   ${D}CHAT message arrival${N}"
echo "Fixture golf data; simulated guests are labelled SIMULATED. Waiting for events..."
echo

# ---- APP: new audit rows -------------------------------------------------
REPLAY="$REPLAY" DB="$DB" C_R="$R" C_G="$G" C_Y="$Y" C_B="$B" C_N="$N" python3 -u - <<'PY' | mask &
import json, os, sqlite3, time
db, replay = os.environ["DB"], int(os.environ["REPLAY"])
R, G, Y, B, N = (os.environ[k] for k in ("C_R", "C_G", "C_Y", "C_B", "C_N"))
HIDE = {"fingerprint"}                       # internal; not for the screen

def rows(after):
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        try:
            return c.execute("SELECT id, actor, action, entity, from_state, to_state, detail"
                             " FROM audit_log WHERE id > ? ORDER BY id", (after,)).fetchall()
        finally:
            c.close()
    except sqlite3.Error:
        return None                            # missing or mid-reset: try again

def show(r):
    _id, actor, action, entity, a, b, detail = r
    try:
        d = {k: v for k, v in json.loads(detail or "{}").items() if k not in HIDE}
    except ValueError:
        d = {}
    colour = (R if action.startswith("auth.") or "refused" in action or "invalidated" in action
              else Y if action == "rsvp.simulated"
              else G if action in ("rsvp.promoted", "approval.approved", "handoff.issued") else "")
    move = f"  {a or '-'} -> {b}" if b else ""
    extra = "  " + " ".join(f"{k}={v}" for k, v in d.items()) if d else ""
    tag = "  [SIMULATED REPLY]" if action == "rsvp.simulated" else ""
    print(f"{time.strftime('%H:%M:%S')} {B}APP    {N} {colour}{action:<24}{N} by {actor:<8} {entity}{move}{extra}{tag}",
          flush=True)

last, seen = 0, None
first = rows(0)
if first:
    last = first[-1][0]
    for r in first[-replay:] if replay else []:
        show(r)
while True:
    got = rows(last)
    if got is None:
        time.sleep(1); continue
    if not got:
        # A reset rebuilds the table: ids start again below `last`.
        top = rows(0)
        if top is not None and (not top or top[-1][0] < last):
            last = 0
            print(f"{time.strftime('%H:%M:%S')} {B}APP    {N} (database was reset)", flush=True)
            continue
        time.sleep(0.7); continue
    for r in got:
        show(r)
    last = got[-1][0]
PY

# ---- SANDBOX: OpenShell events for the agent's sandbox -------------------
(
  while true; do
    SB=$(openshell sandbox list 2>/dev/null | awk 'NR>1 && $1 ~ /^oc-/ {print $1; exit}')
    if [ -z "$SB" ]; then sleep 3; continue; fi      # created on the agent's first tool call
    echo "$(date +%H:%M:%S) ${G}SANDBOX${N} following OpenShell sandbox $SB"
    openshell logs "$SB" --tail --since 1s --source sandbox 2>/dev/null \
      | grep --line-buffered -E '\[ocsf\] .*(DENIED|SSH:OPEN .*ALLOWED)' \
      | while IFS= read -r line; do
          line="${line#\[*\] }"; line="${line#\[sandbox\] }"; line="${line#\[OCSF \] \[ocsf\] }"
          case "$line" in
            *DENIED*) echo "$(date +%H:%M:%S) ${G}SANDBOX${N} ${R}${line}${N}" ;;
            *SSH:OPEN*)        echo "$(date +%H:%M:%S) ${G}SANDBOX${N} ${D}tool call entered the sandbox (ALLOWED)${N}" ;;
            *)                 echo "$(date +%H:%M:%S) ${G}SANDBOX${N} ${line}" ;;
          esac
        done
    sleep 2                                          # sandbox replaced or stream ended: look again
  done
) | mask &

# ---- GATE: private-beta refusals -----------------------------------------
( touch "$ACCESS" 2>/dev/null; tail -n 0 -F "$ACCESS" 2>/dev/null | python3 -u -c '
import json, sys, time
Y, R, N = sys.argv[1:4]
for line in sys.stdin:
    try: e = json.loads(line)
    except ValueError: continue
    g = e.get
    print(time.strftime("%H:%M:%S"), Y + "GATE   " + N, R + str(g("event")) + N, g("channel"), g("chat"),
          "sender=" + str(g("sender")), "reason=" + str(g("reason")), "notice_sent=" + str(g("notice_sent")),
          " (no model, no tool ran)", flush=True)
' "$Y" "$R" "$N" ) &

# ---- CHAT: message arrival at the Gateway (no content is logged) ---------
if [ "$CHAT" = 1 ] && [ -f "$LOGS/openclaw-gateway.log" ]; then
  ( tail -n 0 -F "$LOGS/openclaw-gateway.log" 2>/dev/null \
      | grep --line-buffered -E 'polling batch spooled|\[cron\].*(run|fired|started)' \
      | while IFS= read -r line; do
          case "$line" in
            *spooled*) echo "$(date +%H:%M:%S) ${D}CHAT    Telegram message received by the OpenClaw Gateway${N}" ;;
            *)         echo "$(date +%H:%M:%S) ${D}CHAT    scheduler: ${line#*\] }${N}" ;;
          esac
        done ) | mask &
fi
wait
