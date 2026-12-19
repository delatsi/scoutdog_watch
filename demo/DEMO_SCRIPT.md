# Three-minute demo script

Record the real runtime. Every agent reply comes from a live OpenClaw turn.
Each reply ends with one notice line ("Sample data, not live availability.
Nothing is booked."); keep it on screen.

Two ways to run it. **A (Telegram)** is the intended recording once the bot is
connected; it has not been run yet. **B (local)** was rehearsed end to end on
Dec 19 (`demo/transcripts/agent-demo-20261219T011419Z.md`, 18 of 18 host-side
checks) and is the fallback. In B, guest replies are simulated and say so.

## Before recording

```bash
WITH_OPENCLAW_GATEWAY=1 scripts/start_services.sh   # containers only; skip on a workstation
scripts/reset.sh                                    # B: seeded state, demo clock Thu Dec 17 9:00 am PT
# A instead of the line above: scripts/telegram_setup.sh
openshell status                                    # Connected
openclaw --profile sundayclub sandbox explain | head -8     # backend: openshell
ask() { openclaw --profile sundayclub agent --local --agent main --session-id demo --message "$1"; }
```

1080p, font zoomed, notifications off, no credentials on screen. Turns take
10 to 40 seconds; trim waits in editing, never cut or reorder output.

## Shots

| Time | Say | Do (A: in the Telegram group / B: `ask "..."`) | Must be visible |
|---|---|---|---|
| 0:00 | "Getting four people onto a golf course takes three apps and a group chat. The Sunday Club is one OpenClaw agent that does it. Play more, plan less." | Title card | Name, tagline |
| 0:15 | "I didn't ask for this. The scheduler ran, and the agent opened the conversation." | A: `openclaw --profile sundayclub automations run <deal-discovery id> --wait`, message arrives in Telegram. B: `ask "Scheduled run: send the owner this weekend's golf recommendation."` | Top pick with reasons, "Want me to invite the crew?" |
| 0:40 | "One word from me and the crew is invited." | "Yes, invite Alex, Blair, Casey and Devon." | A: one invitation message in the group. B: "simulated outbox" |
| 0:55 | "I hold seat one. Three get in, the fourth waits, a repeat reply changes nothing." | A: four accounts reply "in"; one repeats. B: "Simulate their replies in this order: Blair in, Alex in, Casey in, Devon in." | Three confirmed, Devon waitlisted |
| 1:15 | "Blair drops out. The seat goes to the next in line, in one database transaction." | A: Blair's account sends "out". B: "Simulate Blair dropping out." | Devon promoted |
| 1:25 | "Nothing gets booked. I approve an exact plan." | "Request approval." then "Approved. Give me the booking handoff." | Plan, price each and total, "No payment was made" |
| 1:40 | "The price changes, so my approval is void and there is no handoff." | "The course just called: it is now 75 dollars per player, all-in. Update it and give me the handoff again." | "$75.00 each, all fees included", earlier approval no longer applies |
| 1:50 | "One briefing: crew, cost, weather, practice for this course, what to wear." | "Give me the game-day briefing." | Single notice line |
| 2:05 | "Family trip. Two morning rounds, two hundred dollars, family time off limits." | The San Diego prompt from `scripts/agent_demo.sh`, then "What if my budget were only 150 dollars?" | $184.00 plan, then an honest "won't fit" |
| 2:25 | "The tool runs inside NVIDIA OpenShell. These denials come from the sandbox, not from the model being polite. And here is what is still open." | `cat security/openshell-policy.yaml`; "Run the sandbox self-test."; `openshell logs <sandbox> \| grep DENIED \| tail -3`; `tail -8 security/evidence/06-attack-tests.txt` | Denied file, egress and code write; the OCSF DENIED line; the two OPEN GAP lines |
| 2:50 | "The Sunday Club. Sample data today, real boundaries already." | Repo URL | |

## Fallbacks

- If a turn is cut off, ask "what happened?": the agent runs `activity` and
  reports what is already saved. Repeating a request is safe.
- If the agent paraphrases a number, show `bin/sunday-club club status`.
- Never claim live tee times or a booking. In B, never present simulated
  replies as real messages.
