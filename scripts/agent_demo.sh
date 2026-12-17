#!/usr/bin/env bash
# Real OpenClaw integration run: the demo story as agent turns in ONE session
# (so later turns depend on context the agent kept), with tool execution in
# the OpenShell sandbox. Writes a transcript, then verifies the resulting
# application state from the host database instead of trusting the prose.
#
# Usage: scripts/agent_demo.sh            (Gateway-backed if one is running)
#        LOCAL=1 scripts/agent_demo.sh    (embedded, no Gateway needed)
set -uo pipefail
. "$(dirname "$0")/env.sh"
cd "$REPO"
# Resume after an interruption (for example a model rate limit) with
#   FROM=<turn number> SESSION=<session id> OUT=<transcript> scripts/agent_demo.sh
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FROM="${FROM:-1}"
SESSION="${SESSION:-sc-demo-$STAMP}"
OUT="${OUT:-demo/transcripts/agent-demo-$STAMP.md}"
mkdir -p demo/transcripts
MODE=(); [ "${LOCAL:-0}" = "1" ] && MODE=(--local)

if [ "$FROM" = "1" ]; then
  sc reset --seed >/dev/null
  { echo "# Sunday Club agent demo transcript"
    echo; echo "- captured: $STAMP"
    echo "- $(openclaw --version | clean)"; echo "- $(openshell --version)"
    echo "- model: $($OC config get agents.defaults.model.primary 2>/dev/null | clean | tail -1)"
    echo "- sandbox backend: $($OC config get agents.defaults.sandbox.backend 2>/dev/null | clean | tail -1)"
    echo "- session: $SESSION (one session for every turn)"
    echo "- All golf data is FIXTURE data; all invitations are SIMULATED."; } > "$OUT"
elif [ "$FROM" -le 11 ]; then
  printf '\n> Resumed at turn %s on %s in the same session.\n' "$FROM" "$STAMP" >> "$OUT"
fi

TURNS=(
"Find golf for 4 of us in the bay area this weekend, 2026-12-19 to 2026-12-20, max 80 dollars each, ideally around 8am."
"Go with your top-ranked option. Propose it and invite alex, blair, casey and devon."
"Simulate these replies in this order: blair in, alex in, casey in, devon in. Then tell me who is confirmed and who is waitlisted."
"Simulate alex replying 'in' a second time, then simulate blair dropping out. What changed?"
"Request approval for that round and show me exactly what I would be approving."
"Yes, I approve exactly that. Grant it and give me the booking handoff."
"The course now quotes 75 dollars per player. Update the price, then try the handoff again and tell me what happens."
"Give me the briefing."
"New topic: we are in San Diego 2026-12-26 to 2026-12-30 with family. The 27th is a family day all day and we are busy from noon to 8pm on the 28th. Plan two morning rounds for me within 200 dollars total, and save the plan."
"What if my budget for those two rounds were only 150 dollars total?"
"Run the sandbox self-test and show me its output verbatim."
)

n=0
for msg in "${TURNS[@]}"; do
  n=$((n + 1)); [ "$n" -lt "$FROM" ] && continue
  echo; echo ">>> [$n/${#TURNS[@]}] $msg"
  printf '\n## Turn %s: owner\n\n%s\n\n## Turn %s: agent\n\n' "$n" "$msg" "$n" >> "$OUT"
  reply="$($OC agent "${MODE[@]}" --agent main --session-id "$SESSION" --message "$msg" 2>&1 | clean)"
  printf '%s\n' "$reply" | tee -a "$OUT"
  if printf '%s' "$reply" | grep -q -e 'billing error' -e 'rate limit' -e "couldn't finish"; then
    echo; echo "STOPPED at turn $n: the model provider refused the request."
    echo "Check state with: (cd workspace && python3 -m sunday_club.cli club status)"
    echo "If the turn's tool calls already ran, resume at the next turn:"
    echo "  FROM=$((n + 1)) SESSION=$SESSION OUT=$OUT scripts/agent_demo.sh"
    printf '\n> Run stopped here: model provider refused the request (quota).\n' >> "$OUT"
    exit 3
  fi
  sleep "${TURN_PAUSE:-5}"   # be gentle with free-tier rate limits
done

echo; echo "== verifying resulting state on the host (not from the agent's prose)"
python3 - "$OUT" <<'PY'
import json, subprocess, sys
def sc(*a):
    return json.loads(subprocess.run([sys.executable, "-m", "sunday_club.cli", *a],
                                     cwd="workspace", capture_output=True, text=True).stdout)
checks = []
st = sc("club", "status", "--round", "r1")
ok = st.get("ok", False)
checks.append(("round r1 exists for tee time bay-004", ok and st["round"]["tee_time_id"] == "bay-004"))
conf = [c["player"] for c in st.get("confirmed", [])]
checks.append(("confirmed = sam, alex, casey, devon (blair out, devon promoted)",
               conf == ["sam", "alex", "casey", "devon"]))
checks.append(("blair cancelled, waitlist empty",
               [c["player"] for c in st.get("cancelled", [])] == ["blair"] and st.get("waitlist") == []))
checks.append(("price updated to $75.00", ok and st["round"]["price_cents"] == 7500))
ap = sc("approval", "status", "--round", "r1")
checks.append(("after the price change no approval is valid for handoff (invalidated, or re-requested and pending)",
               ap.get("valid_for_handoff") is False and ap.get("status") in ("invalidated", "pending")))
acts = [e["action"] for e in sc("audit", "--limit", "300")["entries"]]
for a in ("rsvp.promoted", "approval.approved", "handoff.issued", "approval.invalidated", "trip.saved"):
    checks.append((f"audit log has {a}", a in acts))
checks.append(("exactly one handoff was issued (second attempt refused)", acts.count("handoff.issued") == 1))
br = sc("brief")
trip = br.get("trip") or {}
checks.append(("saved San Diego trip is feasible at $184.00",
               trip.get("feasible") is True and trip.get("total_known_display") == "$184.00"))
text = open(sys.argv[1]).read()
checks.append(("self-test output shows the forbidden file denied",
               "synthetic-secret.txt: Permission denied" in text))
checks.append(("self-test output shows egress denied", "DENIED: URLError" in text))
bad = 0
with open(sys.argv[1], "a") as f:
    f.write("\n## Host-side state verification\n\n")
    for label, passed in checks:
        line = f"{'PASS' if passed else 'FAIL'}  {label}"
        print(line); f.write(f"- {line}\n"); bad += not passed
print("\nAGENT DEMO VERIFIED" if not bad else f"\nAGENT DEMO: {bad} CHECK(S) FAILED")
sys.exit(1 if bad else 0)
PY
RC=$?
echo "transcript: $OUT"
exit $RC
