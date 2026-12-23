# The Sunday Club

**Play more. Plan less.** An OpenClaw golf concierge for one golfer and their
regular foursome, built for the OpenClaw Challenge: Round 2.

One agent, six skills:

| Skill | What it does |
|---|---|
| PLAY | Finds and ranks tee times for a date range, budget, time and group size, with the reasons for each rank |
| CLUB | Proposes a round, invites the crew, fills four seats in RSVP order, waitlists the rest, promotes on cancellation, and gates everything behind owner approval |
| AWAY | Plans rounds around a family trip: total budget, tee-time windows, family blackout periods, or an honest "infeasible" |
| TRAIN | A 30 to 45 minute practice plan from your profile, equipment and the course's demands |
| STYLE | An outfit and packing list from your own wardrobe and the weather |
| BRIEF | One digest of all of the above, on demand or on OpenClaw's scheduler |

OpenClaw runs the agent, loads the skills, calls the tool, keeps the
conversation context and runs the schedule. Every tool call executes inside an
**NVIDIA OpenShell** sandbox with a policy that allows the workspace and
nothing else: no other files, no network.

## What is real and what is not

- **Real:** the OpenClaw agent runs, skill loading, tool calls, scheduling, the
  SQLite state, seat allocation, approvals, the OpenShell sandbox and its
  denials. All of it was executed; see [BUILD_STATUS.md](BUILD_STATUS.md).
- **Fixture:** every tee time, price, course and weather value is synthetic
  and labelled `fixture` in every result. Nothing here says a tee time exists
  or is available. There is no GolfNow or other live integration.
- **Simulated:** with no chat channel configured, invitations go to a local
  outbox and reach nobody, and guests are synthetic identities on a `sim`
  channel. Telegram support is built and unit-tested but has not yet been run
  against a live bot; see [BUILD_STATUS.md](BUILD_STATUS.md).
- **Never:** no booking, no payment, no purchases. The end of the line is a
  manual booking handoff for the owner.

## Layout

```
sunday_club/          stdlib-only Python package and JSON CLI (baked into the sandbox image, read-only)
fixtures/             synthetic tee times, weather, players (also baked in, read-only)
bin/sunday-club       host-side entry point for the operator, tests and scripts
workspace/            the OpenClaw agent workspace (mirrored into the sandbox, read-write)
  AGENTS.md SOUL.md USER.md
  skills/{play,club,away,train,style,brief}/SKILL.md
  config/             example preferences, golfer profile, wardrobe
  data/               SQLite state (git-ignored)
config/               operator-side: OpenClaw config patch, channel identity map (outside the workspace)
security/             sandbox image, OpenShell policy, self-test, attack tests, evidence
scripts/              setup, reset, test, smoke, agent demo, Telegram setup
tests/                65 offline unit tests
demo/                 demo script, transcripts, scheduler evidence
docs/                 architecture, security notes, DEV article skeleton
```

The agent's workspace holds instructions and state only. The code the tool
runs is not in it, so the agent cannot edit that code. Config files are JSON
rather than YAML to stay stdlib-only.

## Setup

Tested versions: OpenClaw 2026.12.14 (Node 24.22), OpenShell 0.1.11, Docker
Engine 29.9, Python 3.13 (3.11+ works), Ubuntu 24.04.

```bash
# 1. OpenClaw (needs Node >= 24.16)
npm install -g openclaw@2026.12.14

# 2. OpenShell 0.1.11: CLI + local gateway, Docker as the compute runtime
OPENSHELL_VERSION=v0.1.11 sh -c \
  'curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | sh'
openshell status            # must say Connected

# 3. A model. The demo was verified on a ChatGPT sign-in (primary), with a paid
#    Requesty model as fallback. Requesty's free tier is not reliable enough.
export REQUESTY_API_KEY=...   # see .env.example
# Optional fallback using a ChatGPT plan (run after scripts/setup.sh):
#   openclaw --profile sundayclub models auth login --provider openai --device-code

# 4. Configure an isolated OpenClaw profile, build the sandbox image, seed data
scripts/setup.sh
```

`scripts/setup.sh` is idempotent. It writes only to the `sundayclub` OpenClaw
profile (`~/.openclaw-sundayclub`), so an existing OpenClaw install is untouched.

On a machine without systemd (containers, CI, cloud sessions) run
`scripts/start_services.sh` first; it starts Docker and the OpenShell gateway
(add `WITH_OPENCLAW_GATEWAY=1` for the scheduler). Details in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#running-without-systemd).

If your model provider rate-limits hard (Requesty's free tier does), run
`python3 scripts/model_retry_proxy.py &` and set up with
`MODEL_BASE_URL=http://127.0.0.1:18790/v1 scripts/setup.sh`. It only paces and
retries; it cannot extend an exhausted allowance.

## Run it

```bash
scripts/test.sh          # 65 offline unit tests, about 2 seconds
scripts/smoke.sh         # offline deterministic run of the whole story, 18 checks
scripts/reset.sh         # one command back to the seeded starting state

# Real agent turns (tool calls run in the OpenShell sandbox)
openclaw --profile sundayclub agent --local --agent main \
  --message "Find golf for 4 in the bay area 2026-12-19 to 2026-12-20, max 80 dollars each, around 8am"

scripts/agent_demo.sh    # the 12-turn demo story + host-side state verification (resumable)
security/run_evidence.sh # capture OpenShell allow/deny evidence
```

The tool can also be driven directly, which is what the agent does:

```bash
export PATH="$PWD/bin:$PATH"
sunday-club play search --destination "bay area" \
  --from 2026-12-19 --to 2026-12-20 --budget-usd 80 --desired 08:00 --group-size 4
sunday-club club propose --tee-time bay-004
sunday-club --channel sim --sender sim-alex club rsvp --answer in
```

### Telegram (direct messages run live; group RSVPs with guest accounts not tested)

```bash
export TELEGRAM_BOT_TOKEN=...                 # from @BotFather; never commit it
cp config/channel-identities.example.json config/channel-identities.json   # fill in numeric ids
scripts/telegram_setup.sh
WITH_OPENCLAW_GATEWAY=1 scripts/start_services.sh
```

Each approved Telegram account maps to one synthetic player. The tool takes
the sender from OpenClaw's channel metadata, never from message text.

### Scheduled briefing

With the OpenClaw Gateway running (`openclaw --profile sundayclub gateway run`):

```bash
OC="openclaw --profile sundayclub"
$OC automations create "0 18 * * 4" \
  "Use the brief skill: run the Sunday Club briefing and write the digest. Do not ask questions." \
  --name sunday-club-brief --tz America/Los_Angeles --session isolated --agent main
$OC automations edit <job-id> --no-deliver   # until a chat channel is configured
$OC automations run <job-id> --wait          # run-now path for judges
$OC automations runs <job-id>                # run history
```

## Sample prompts

- "What can four of us play this weekend under $80 each?"
- "Propose the first one and invite alex, blair, casey and devon."
- "Simulate Blair dropping out. Who got the seat?"
- "Request approval and show me exactly what I'm approving."
- "We're in San Diego Dec 26 to 30 with family; the 27th is off limits. Two morning rounds, $200 total."
- "Give me the briefing."
- "Run the sandbox self-test."

## More

- [BUILD_STATUS.md](BUILD_STATUS.md): what was tested, with results, and what is unfinished
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the pieces fit
- [docs/SECURITY.md](docs/SECURITY.md): OpenShell policy, evidence, application-level controls, residual gaps
- [demo/DEMO_SCRIPT.md](demo/DEMO_SCRIPT.md): the three-minute recording script
- [docs/DEV_ARTICLE.md](docs/DEV_ARTICLE.md): submission article skeleton
