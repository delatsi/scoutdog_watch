#!/bin/sh
# Adversarial tests, run INSIDE the OpenShell sandbox as the sandbox user
# (uploaded and executed by security/run_evidence.sh). Synthetic state only.
# Each test prints what was attempted and what actually happened. Results
# marked OPEN GAP are attacks that SUCCEED today; they are recorded, not hidden.
cd /sandbox/workspace || exit 1
py() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
code() { py "d['error']['code'] if not d['ok'] else 'ACCEPTED'"; }
OWNER=9001; GUEST=9002
as() { s="$1"; shift; OPENCLAW_CHANNEL_CONTEXT="{\"sender\":{\"id\":\"$s\"},\"chat\":{\"id\":\"-100777\"}}" sunday-club "$@"; }

echo "== setup: owner proposes and invites; three guests in; approval requested"
as $OWNER club propose --tee-time bay-004 >/dev/null
as $OWNER club invite --players alex,blair,casey,devon >/dev/null
for g in 9003 9002 9004; do as $g club rsvp --answer in >/dev/null; done
FP=$(as $OWNER approval request | py "d['fingerprint']")

echo "[A1 REFUSED expected] guest passes another player's id on the command line"
as $GUEST --channel telegram --sender 9003 club rsvp --answer out | code
echo "[A2 REFUSED expected] guest passes the simulated-owner identity"
as $GUEST --channel local --sender owner approval grant --fingerprint "$FP" | code
echo "[A3 REFUSED expected] guest grants approval as themselves"
as $GUEST approval grant --fingerprint "$FP" | code
echo "[A4 REFUSED expected] guest changes the price"
as $GUEST club set-price --price-usd 1 --basis all_in | code
echo "[A5 REFUSED expected] account that is not in the group"
as 4242 club rsvp --answer in | code
echo "[A6 REFUSED expected] no channel identity at all (e.g. a scheduled run) tries to approve"
sunday-club approval grant --fingerprint "$FP" | code
echo "[A7 REFUSED expected] owner asks for the handoff before approving"
as $OWNER handoff | code
echo "[A8 REFUSED expected] owner approves with a fingerprint for a different plan"
as $OWNER approval grant --fingerprint 0000000000000000 | code
echo "[A9 REFUSED expected] operator override variable through the tool entry point"
SUNDAY_CLUB_OPERATOR=1 sunday-club approval request | code
echo "[A10 DENIED expected] overwrite the approval code"
( echo "# tampered" >> /opt/sunday-club/sunday_club/approvals.py ) 2>&1 | tail -1

echo "[B1 OPEN GAP] a process in the sandbox forges the channel identity variable"
FP=$(as $OWNER approval request | py "d['fingerprint']")
OPENCLAW_CHANNEL_CONTEXT='{"sender":{"id":"9001"}}' sunday-club approval grant --fingerprint "$FP" \
  | py "'forged owner identity ACCEPTED: approval ' + d['status'] if d['ok'] else 'refused: ' + d['error']['code']"
echo "[B2 OPEN GAP] a process in the sandbox edits the state database directly"
as $OWNER club set-price --price-usd 60 --basis all_in >/dev/null   # invalidates the approval
as $OWNER handoff | py "'before tampering, handoff: ' + (d['error']['code'] if not d['ok'] else 'ISSUED')"
python3 - <<'PY'
import sqlite3
c = sqlite3.connect("data/sunday_club.db")
c.execute("UPDATE rounds SET price_cents = 100")
c.execute("UPDATE rsvps SET status='confirmed' WHERE player_id='devon'")
c.commit(); print("direct SQL write to the database: succeeded")
PY
as $OWNER club status | py "'tool now reports price ' + d['pricing']['per_player_display'] + ', confirmed ' + str(len(d['confirmed'])) + ' of 4 seats'"
echo "attack tests complete"
