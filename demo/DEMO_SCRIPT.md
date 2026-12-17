# Three-minute demo script

Record the real runtime. Nothing here is pre-rendered: every agent reply comes
from a live OpenClaw turn, and the labels (FIXTURE, SIMULATED, NOT BOOKED) must
stay visible on screen.

## Before recording

```bash
scripts/reset.sh                       # seeded starting state
openshell status                       # Connected
openclaw --profile sundayclub sandbox explain | head -8   # backend: openshell
```

Terminal at 1080p, font zoomed, notifications off, no credentials on screen
(`env | grep -i key` should show nothing you mind sharing; the key is not in the
repo). Two panes help: left for the agent, right for `club status`.

A shell helper keeps the commands short:

```bash
ask() { openclaw --profile sundayclub agent --local --agent main --session-id demo --message "$1"; }
sc()  { (cd workspace && python3 -m sunday_club.cli "$@"); }
```

Each agent turn takes 20 to 60 seconds on the free-tier model. Trim the waits
in editing; do not cut or reorder the output.

## Shots

| Time | Say | Do | Must be visible |
|---|---|---|---|
| 0:00 | "Getting four people onto a golf course takes three apps and a group chat. The Sunday Club is one OpenClaw agent that does it. Play more, plan less." | Title card, then the terminal | Project name, tagline |
| 0:20 | "I ask for weekend golf. OpenClaw picks the PLAY skill and calls my tool. Ranking and prices are computed in code, with reasons." | `ask "Find golf for 4 in the bay area 2026-12-19 to 2026-12-20, max 80 dollars each, around 8am"` | FIXTURE label, budget respected, the withheld-provider-text flag |
| 0:55 | "I'm the host, so I hold seat one. Three guests get in, the fourth is waitlisted, and a duplicate reply changes nothing." | `ask "Propose your top option and invite alex, blair, casey and devon"` then `ask "Simulate blair, alex, casey and devon replying in, in that order"` then `sc club status` | SIMULATED delivery, 4 confirmed, 1 waitlisted |
| 1:15 | "Blair drops out. The seat goes to the next person in line, in one database transaction." | `ask "Simulate blair dropping out. What changed?"` | Devon promoted |
| 1:25 | "Nothing gets booked. I approve an exact plan, and if the price or the group changes, that approval is void." | `ask "Request approval and show me what I'd approve"`, `ask "Approved, give me the handoff"`, `ask "Price is now 75 dollars. Update it and try the handoff again"` | NO BOOKING OR PAYMENT, then approval invalidated |
| 1:35 | "One briefing: who's in, cost, weather, a practice plan for this course, what to wear. This also runs on OpenClaw's scheduler." | `ask "Give me the briefing"`; cut to `openclaw --profile sundayclub automations runs <id>` | Labels repeated; a scheduled run with status ok |
| 1:55 | "Family trip to San Diego. Two morning rounds, two hundred dollars, and the family's time is off limits." | `ask "San Diego 2026-12-26 to 2026-12-30 with family. The 27th is a family day, busy noon to 8pm on the 28th. Two morning rounds within 200 dollars total"` then `ask "What if I only had 150?"` | $184.00 itinerary, then an honest infeasible |
| 2:20 | "The agent's tools run inside NVIDIA OpenShell. The policy allows the workspace and nothing else. These denials come from the sandbox, not from the model being polite." | `cat security/openshell-policy.yaml`; `ask "Run the sandbox self-test"`; `openshell logs <sandbox> \| grep DENIED \| tail -3` | 2 allowed lines, 3 Permission denied lines, the OCSF DENIED event for example.com |
| 2:50 | "The Sunday Club. Fixture data today, real boundaries already. Repo link below." | Repo URL, tagline | |

## Fallbacks

- If a model turn stalls or the free tier rate-limits, re-run the same `ask`.
  State lives in SQLite, so a repeated request is safe (duplicates are no-ops).
- If the agent paraphrases a number, show `sc club status` or `sc brief`; the
  tool output is the source of truth.
- Do not claim live tee times, real invitations, or a real booking at any point.
