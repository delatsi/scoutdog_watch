#!/usr/bin/env python3
"""Offline, deterministic smoke test of the whole demo story (no OpenClaw).

Uses a throwaway database and a pinned clock, drives the same CLI the agent
uses, and checks the outcomes that matter. Exit status 0 means every check
passed.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ["SUNDAY_CLUB_DB"] = str(Path(tmp.name) / "smoke.db")
os.environ["SUNDAY_CLUB_NOW"] = "2026-12-17T10:00:00"
import shutil  # noqa: E402
home = Path(tmp.name) / "workspace"
(home / "config").mkdir(parents=True)
for f in (ROOT / "workspace" / "config").glob("*.example.json"):
    shutil.copy(f, home / "config" / f.name)
os.environ["SUNDAY_CLUB_HOME"] = str(home)
os.environ.pop("OPENCLAW_CHANNEL_CONTEXT", None)

from sunday_club import cli  # noqa: E402

failures = 0


def run(*argv):
    return cli.run([str(a) for a in argv])[1]


def check(label, cond):
    global failures
    failures += 0 if cond else 1
    print(f"{'PASS' if cond else 'FAIL'}  {label}")


def sim(p):
    return ["--channel", "sim", "--sender", f"sim-{p}"]


run("reset", "--seed")
s = run("play", "search", "--destination", "bay area", "--from", "2026-12-19", "--to",
        "2026-12-20", "--budget-usd", "80", "--desired", "08:00", "--group-size", 4)
check("PLAY ranks bay-004 first, all options within $80, all labelled fixture",
      s["options"][0]["tee_time_id"] == "bay-004"
      and all(o["total_known_cents"] <= 8000 and o["data_status"] == "fixture" for o in s["options"]))
check("PLAY withholds instruction-like provider text", "attacker" not in str(s))

rid = run("club", "propose", "--tee-time", "bay-004")["round"]["round_id"]
inv = run("club", "invite", "--round", rid, "--players", "alex,blair,casey,devon,eli")
check("CLUB invites 4 approved recipients, skips eli, marks delivery SIMULATED",
      len(inv["invited"]) == 4 and inv["skipped"][0]["player"] == "eli" and "SIMULATED" in inv["delivery"])
for p in ("alex", "blair", "casey", "devon"):
    st = run(*sim(p), "club", "rsvp", "--round", rid, "--answer", "in")
check("CLUB host + 3 confirmed, 4th waitlisted",
      [c["player"] for c in st["confirmed"]] == ["sam", "alex", "blair", "casey"]
      and [w["player"] for w in st["waitlist"]] == ["devon"])
dup = run(*sim("alex"), "club", "rsvp", "--round", rid, "--answer", "in")
check("CLUB duplicate RSVP takes no seat", dup["result"]["duplicate"] and dup["seats_open"] == 0)
out = run(*sim("blair"), "club", "rsvp", "--round", rid, "--answer", "out")
check("CLUB cancellation promotes devon", out["result"]["promoted"] == "devon")
check("CLUB unknown sender rejected",
      run("--channel", "sim", "--sender", "sim-mallory", "club", "rsvp", "--round", rid,
          "--answer", "in")["error"]["code"] == "unknown_sender")

check("APPROVAL handoff refused before approval",
      run("handoff", "--round", rid)["error"]["code"] == "approval_required")
fp = run("approval", "request", "--round", rid)["fingerprint"]
check("APPROVAL guest cannot approve",
      run(*sim("alex"), "approval", "grant", "--round", rid, "--fingerprint", fp)["error"]["code"] == "not_owner")
run("approval", "grant", "--round", rid, "--fingerprint", fp)
h = run("handoff", "--round", rid)
check("HANDOFF is manual only: nothing booked or paid",
      h["ok"] and not h["booking_executed"] and not h["payment_executed"])
run("club", "set-price", "--round", rid, "--price-usd", "75", "--basis", "green_fee")
check("APPROVAL invalidated by a price change",
      run("handoff", "--round", rid)["error"]["code"] == "approval_required")

sd = ("away", "plan", "--destination", "san diego", "--from", "2026-12-26", "--to", "2026-12-30",
      "--rounds", 2, "--latest", "10:00", "--blackout", "2026-12-27T00:00/2026-12-27T23:59",
      "--blackout", "2026-12-28T12:00/2026-12-28T20:00")
a = run(*sd, "--total-budget-usd", "200", "--save")
check("AWAY San Diego: 2 morning rounds for $184.00, family blocks respected",
      a["feasible"] and a["itinerary"]["total_known_display"] == "$184.00"
      and [r["tee_time_id"] for r in a["itinerary"]["rounds"]] == ["sd-001", "sd-003"])
b = run(*sd, "--total-budget-usd", "150")
check("AWAY over-budget request is reported infeasible", b["feasible"] is False and b["itinerary"] is None)
check("AWAY flags the tee time with no price", a["missing_data"]["tee_times_without_price"] == ["sd-008"])

t = run("train", "plan", "--minutes", 40, "--round", rid)
check("TRAIN 40-minute plan labelled as a recommendation",
      t["total_minutes"] == 40 and "RECOMMENDATION" in t["kind"])
o = run("style", "outfit", "--round", rid)
check("STYLE outfit from inventory with labelled fixture weather, reports the rain-gear gap",
      o["weather"]["data_status"] == "fixture" and any("rain" in g for g in o["inventory_gaps"]))
br = run("brief", "--round", rid)
check("BRIEF consolidates round, RSVPs, approval, costs, weather, practice, outfit, trip",
      all(k in br for k in ("round", "rsvp", "approval", "costs", "weather", "practice",
                            "outfit", "packing_list", "trip"))
      and br["approval"]["status"] == "invalidated" and br["trip"]["feasible"])
au = run("audit", "--limit", 200)
check("AUDIT log records transitions and redacts sender ids",
      any(e["action"] == "rsvp.promoted" for e in au["entries"]) and "sim-mallory" not in str(au))

print(f"\n{'SMOKE TEST PASSED' if not failures else f'SMOKE TEST FAILED ({failures})'}")
sys.exit(1 if failures else 0)
