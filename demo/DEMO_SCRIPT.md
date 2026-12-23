# Three-minute demo: shot list

Record the real runtime. Every agent reply comes from a live OpenClaw turn.
Never cut or reorder output inside a shot; trim waiting time only. Keep each
reply's last line (the data notice) on screen.

The video has three parts. Part 1 is on your phone in Telegram. Parts 2 and 3
are a terminal. If Telegram is not available when you record, Part 2 alone
covers the whole story from the terminal.

**For the North Pole Security award the video must show OpenShell completing a
real task and blocking actions.** That is Part 3; do not cut it for time.

## Before recording

```bash
. scripts/env.sh
WITH_OPENCLAW_GATEWAY=1 scripts/start_services.sh      # containers only
openshell status                                       # Connected
openclaw --profile sundayclub sandbox explain | head -8        # backend: openshell
openclaw --profile sundayclub channels status --probe | grep -i telegram
```

Screen: 1080p, terminal font large, notifications off, no tokens or account
ids visible (do not show `config/channel-identities.json` or the env file).

Order matters, because Telegram and the terminal walk-through use different
identity modes and switching resets the demo data:

1. Record **Part 1** first (Telegram mode: `scripts/telegram_setup.sh` already run;
   with `DEMO_CREW=1` if you are recording Part 1b).
2. Then run `scripts/reset.sh` and record **Part 2** (terminal mode, guests simulated).
3. Record **Part 3** last.

## Checks before you press record

1. Only one machine is running the bot (the build container's Gateway is stopped).
2. Decide the model and say which in the write-up: `scripts/use_model.sh show`.
   Requesty turns take about 85 seconds, the ChatGPT model about 40; trim the waits.
3. Dry-run each part once, in order, then reset and record. A dry run of Part 2
   changes the data, so run `scripts/reset.sh` again before the real take.
4. The sample tee times sit on a fixed demo calendar (the weekend of Dec 19 to
   20). Say "sample data on a fixed demo calendar" once so the dates do not look stale.
5. Shot 4 needs a date within six days of today, or the forecast is out of range.
6. Nothing sensitive on screen: no env file, no `config/channel-identities.json`,
   no unmasked `automations list`, no Requesty or AWS console tabs.
7. After Part 2 the bot is in terminal mode. When you finish recording, run
   `scripts/telegram_setup.sh` to put the Telegram bot back for judges.

Voice: narration is not required by the challenge, but clarity of the demo is a
judging criterion. Either read the "Say" column aloud, or record silently and put
the same lines on screen as captions. Do one or the other for every shot.

## Part 1: Telegram (about 50 seconds)

| # | Time | Say | Do | Must be visible |
|---|---|---|---|---|
| 1 | 0:00 | "Getting four people onto a golf course takes three apps and a group chat. The Sunday Club is one OpenClaw agent that does it. Play more, plan less." | Title card | Name, tagline |
| 2 | 0:10 | "I didn't ask for this. OpenClaw's scheduler ran the job and the agent opened the conversation." | Terminal: `openclaw --profile sundayclub automations list \| grep sunday-club \| cut -c38-112` (the cut hides the column with your Telegram id), then `openclaw --profile sundayclub automations run <deal-discovery id> --wait`. Cut to phone: the message arrives. | The weekly schedule; the top pick with reasons; "Want me to invite the crew?"; the sample-data notice |
| 3 | 0:30 | "It knows who I am from Telegram itself, not from what I type." | Phone: "Who am I?" | "host", and the linked demo profile Sam (your Telegram name may also appear) |
| 4 | 0:40 | "Real data when it's real: an actual course, the actual forecast, with the source." | Phone: "What's the forecast at TPC Harding Park on <a date within 6 days>?" | "National Weather Service, retrieved <time>" |

Say "run now" out loud for shot 2 if you trigger it by hand; do not present it
as the job firing at its weekly time. The evidence that a job fired by itself
is in `demo/evidence/README.md` (optional two-second insert of that table).

### Part 1b: the crew, on the phone (about 30 seconds, simulated guests)

Needs the demo crew switched on: `DEMO_CREW=1 scripts/telegram_setup.sh` (this
resets the demo data). Tool-level behaviour is tested (`tests/test_demo_crew.py`);
**rehearse these four messages from Telegram once before recording.** If they
work, skip shots 5 to 7 in Part 2 and start Part 2 at shot 8.

| # | Say | Send on the phone | Must be visible |
|---|---|---|---|
| 4a | "One word and the crew is invited. My real crew isn't on the bot yet, so in this take the guests are simulated, and the bot says so." | "Yes, invite Alex, Blair, Casey and Devon." | Invitations recorded, "simulated" |
| 4b | "I hold seat one. Three get in, the fourth waits. The replies are simulated; the seat logic is the real code." | "Simulate the crew replying in this order: Blair in, Alex in, Casey in, Devon in." | Each reply marked simulated; three confirmed, Devon waitlisted |
| 4c | "A repeat reply changes nothing. Blair drops out and the seat goes to the next in line." | "Simulate Alex replying in a second time, then Blair dropping out." | No change for the repeat; Devon promoted |

Say once, plainly: real guests would reply from their own Telegram accounts;
that path is built and not yet run with real people.

Optional shot, only if it has worked end to end beforehand: send a booking-app
screenshot and show the ranked reply ending "Real offers you supplied; price
and availability can change before you book."

## Part 2: the crew, approval, briefing, trip (terminal, about 85 seconds)

```bash
scripts/reset.sh
ask() { openclaw --profile sundayclub agent --agent main --session-id demo-video --message "$1"; }
```

Guest replies here are simulated and the agent says so. Say it too. The prompts
below are word for word the ones rehearsed by `scripts/agent_demo.sh`; keep
them exact, in this order, in one session.

| # | Time | Say | Type | Must be visible |
|---|---|---|---|---|
| 5 | 0:50 | "One word and the crew is invited. In this take the guests are simulated." | `ask "Scheduled run: send the owner this weekend's golf recommendation."` then `ask "Yes, invite Alex, Blair, Casey and Devon."` | Invitations recorded, "simulated" |
| 6 | 1:05 | "I hold seat one. Three get in, the fourth waits." | `ask "There is no chat channel in this run, so simulate their replies in this order: Blair in, Alex in, Casey in, Devon in."` | Three confirmed, Devon waitlisted |
| 7 | 1:20 | "A repeat reply changes nothing. Then Blair drops out and the seat goes to the next in line, in one database transaction." | `ask "Simulate Alex replying in a second time, then Blair dropping out."` | No change for the repeat; Devon promoted |
| 8 | 1:30 | "Nothing gets booked. I approve one exact plan and get a manual checklist." | `ask "Request approval."` then `ask "Approved. Give me the booking handoff."` | Price each and for the group; "No payment was made" |
| 9 | 1:45 | "The price changes, so my approval is void." | `ask "The course just called: it is now 75 dollars per player, all-in. Update it and give me the handoff again."` | New price; earlier approval no longer applies |
| 10 | 1:55 | "One briefing: crew, cost, weather, practice for this course, what to wear." | `ask "Give me the game-day briefing."` | One notice line |
| 11 | 2:05 | "Holiday trip. Two morning rounds, two hundred dollars, family time off limits." | The San Diego prompt from `scripts/agent_demo.sh`, then `ask "What if my budget were only 150 dollars?"` | The two-round plan under $200; then an honest "won't fit" |

Proof the numbers are the tool's, not the model's (two-second insert):
`bin/sunday-club club status | head -30`.

## Part 3: OpenShell (about 35 seconds)

| # | Time | Say | Do | Must be visible |
|---|---|---|---|---|
| 12 | 2:20 | "Every tool call ran inside NVIDIA OpenShell. This is the whole policy: code read-only, one writable folder, no network." | `cat security/openshell-policy.yaml` | `read_only`, `read_write`, `hard_requirement`, no network section |
| 13 | 2:30 | "Same sandbox, now misbehaving: a forbidden file, a write outside the workspace, a network call, and an attempt to rewrite the approval code. All denied by the sandbox, not by the model being polite." | `ask "Run the sandbox self-test."` | Lines 1 to 6: ALLOWED, ALLOWED, then four DENIED |
| 14 | 2:42 | "OpenShell's own log of the network denial." | `openshell logs "$(openshell sandbox list \| awk 'NR==2{print $1}')" \| grep DENIED \| tail -3` (check beforehand that this prints the sandbox's log; otherwise copy the name from `openshell sandbox list`) | `NET:OPEN ... DENIED ... example.com:443` |
| 15 | 2:50 | "And what is still open: from inside the sandbox the state database is writable and the identity variable can be forged. That is documented, not hidden." | `tail -5 security/evidence/06-attack-tests.txt` | The two OPEN GAP lines |
| 16 | 2:58 | "The Sunday Club. Play more, plan less." | Repo URL card | |

The forbidden file and endpoint are synthetic. Say "synthetic" once.

## If something goes wrong while recording

- A turn stalls or is cut off: ask "what happened?". The agent reads what was
  already saved; repeating a request does not duplicate anything.
- The agent paraphrases a number: show `bin/sunday-club club status`.
- The bot does not answer on Telegram: the Gateway is down. Run the
  `start_services.sh` line again and wait 30 seconds.
- Over three minutes: drop shot 4, then shot 3, then shot 10. Keep 2, 5 to 9,
  11 and all of Part 3.

## Claims to avoid on camera

- Live tee-time availability, or that anything was booked.
- That simulated guest replies were real messages.
- That the weekly job fired at its weekly time (only a one-shot copy did).
- That the sandbox makes the database tamper-proof.
