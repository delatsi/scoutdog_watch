# Build status

Last updated: 2026-12-17. Everything under "Verified" was executed in this
build; nothing is listed there on the strength of having been written.

## Tested versions

| Component | Version |
|---|---|
| OpenClaw | 2026.12.14 (2b74bd8), Node 24.22.3 |
| `@openclaw/openshell-sandbox` plugin | 2026.12.14 (installed from npm) |
| NVIDIA OpenShell CLI + gateway | 0.1.11 (Debian package, checksum verified) |
| OpenShell supervisor image | `quay.io/ai-openshell/supervisor:0.1.11` |
| Compute runtime | Docker Engine 29.9.3 |
| Sandbox image | `sunday-club-sandbox:0.1` (`python:3.12-slim` base) |
| Model | `requesty/nemotron-3-ultra-550b-a55b`, fallback `requesty/gemma-4-31b-it` (Requesty free tier) |
| Python | 3.13.18 (host), 3.12 (sandbox) |
| OS | Ubuntu 24.04, Linux 6.18, x86_64, no systemd, no KVM |

## Acceptance tests

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Real OpenClaw session invokes the provider tool; labelled results respect budget and dates | **Verified** | `demo/transcripts/`; unit tests `tests/test_play.py` |
| 2 | Host + 3 confirmed, 4th waitlisted; duplicates take no seat; cancellation promotes; no overbooking under concurrency | **Verified** at tool level; seating and waitlist also via the agent | `tests/test_club.py` (threads x5 and separate processes); `scripts/smoke.sh`; agent transcript turn 3. Duplicate and cancellation have not yet been driven through an agent turn. |
| 3 | No booking or payment; approval explicit; stale approvals invalidated | **Verified** at tool level; approval request also via the agent | `tests/test_approvals.py`; `scripts/smoke.sh`. Grant, handoff and invalidation have not yet been driven through an agent turn. |
| 4 | San Diego Dec 26 to 30: two morning rounds <= $200, family block respected, or infeasible; missing-data and over-budget cases | **Verified** at tool level; not yet driven through an agent turn | `tests/test_away.py`: $184.00 itinerary; $150 budget infeasible, $34.00 over; `sd-008` flagged as missing price |
| 5 | Personalised practice, outfit and digest with marked weather and source | **Verified** | `tests/test_train_style_brief.py`; scheduled briefing run |
| 6 | OpenShell: allowed operation succeeds; forbidden synthetic file and endpoint denied; residual trust boundaries documented | **Verified** | `security/evidence/`; `docs/SECURITY.md` |
| 7 | Fresh setup instructions, one reset command, deterministic smoke test, real agent demo path, versions and unfinished work recorded | **Verified** in this environment | `scripts/setup.sh` (run twice, idempotent), `scripts/reset.sh`, `scripts/smoke.sh`, `scripts/agent_demo.sh`. Not yet repeated on a second, clean machine. |

## Completed tests

- `scripts/test.sh`: 46 unit tests pass (about 2 s, offline).
- `scripts/smoke.sh`: 18 of 18 checks pass (offline, pinned clock, throwaway DB).
- OpenClaw skill discovery: all six skills `ready`, source `openclaw-workspace`.
- OpenClaw agent turn, embedded (`agent --local`): PLAY search returned labelled fixture results.
- OpenClaw agent turn with OpenShell backend: propose + invite executed inside sandbox `oc-…`; state visible afterwards in the host database (mirror sync).
- OpenShell policy probe, direct (`openshell sandbox exec`) and through the agent's `exec` tool: 2 allowed, 3 denied, with matching `DENIED` events in the OpenShell log.
- OpenClaw scheduler: a one-shot briefing automation fired at its scheduled time through the Gateway, status `ok`, 33 s (`demo/evidence/scheduled-brief-run.json`).
- Agent demo story (`scripts/agent_demo.sh`), one session, tools in the sandbox: **turns 1 to 3 of 11 completed**
  (search with budget respected, propose + simulated invites using "your top-ranked option" from context,
  four simulated RSVPs resulting in 3 confirmed + 1 waitlisted in the host database). The run then hit
  Requesty's free-model rate limit and was stopped. See `demo/transcripts/`.
- Separately verified through the agent in earlier single turns: approval request with fingerprint,
  sandbox self-test (twice), scheduled briefing.

## Known issues and unfinished work

- **BLOCKER: model quota.** The Requesty account has a zero balance. The paid
  default model fails with a billing error. The free-tier models work but have
  a rate limit that roughly 60 model calls exhausted ("You've hit the rate
  limit for free models. Retry later or switch to a paid model, which requires
  a positive account balance"). While throttled, some requests return HTTP 402,
  which OpenClaw treats as a billing failure and ends the turn. The optional
  `scripts/model_retry_proxy.py` paces and retries those, which helps with
  short throttling but not with an exhausted allowance. Finishing the 11-turn
  agent run and recording the video need either a funded Requesty account or
  another provider key. `scripts/agent_demo.sh` stops cleanly at the first
  refused turn and prints the resume command.
- **Free-tier model quality.** Turns take 20 to 90 seconds. In an early run
  the model omitted the budget flag and did its own group-total arithmetic;
  the tool now returns group totals and the PLAY skill says to pass every
  constraint. The tool output remains authoritative. One scheduled briefing
  wrote "PDT" in December; `AGENTS.md` now says to write "PT".
- **Free-tier data terms.** Requesty lists these models as retaining prompts
  for 30 days and allowing training use. Only synthetic data was sent.
- **No real messaging channel.** Telegram was not configured (no bot
  credentials). Invitations are simulated and labelled. The
  `agent_channel` transport is implemented but untested against a live channel.
- **No live tee-time source.** Fixture provider only, by design for the MVP.
- **Recurring automations have not reached their first scheduled time.** The
  weekly briefing and deal-discovery jobs are defined and listed
  (`demo/evidence/automations-list.txt`); only the one-shot briefing has
  actually fired on schedule. Automations live in the local OpenClaw profile,
  so they must be recreated on another machine (commands in the README).
- **Mirror mode trust path** and other residual gaps: see `docs/SECURITY.md`.
- **Not done:** demo video recording, DEV post, OpenShell feedback survey
  (required for the sponsor track), second-machine reproduction.
- `scripts/setup.sh` does not install OpenClaw or OpenShell itself; it checks
  for them and stops with instructions.

## Next task

0. Resolve the model quota (fund Requesty or add another provider key), then run
   `scripts/agent_demo.sh` to completion and commit the transcript.
1. Record the three-minute video from `demo/DEMO_SCRIPT.md` on the real runtime.
2. Fill the evidence placeholders in `docs/DEV_ARTICLE.md`, check the official
   submission template, confirm sponsor-track eligibility and send the
   OpenShell feedback survey.
3. Optional, if time allows: wire one real channel (Telegram) with approved
   test recipients; bake the tool into the sandbox image read-only.

## Demo commands

```bash
scripts/reset.sh
scripts/test.sh && scripts/smoke.sh
openclaw --profile sundayclub agent --local --agent main --session-id demo \
  --message "Find golf for 4 in the bay area 2026-12-19 to 2026-12-20, max 80 dollars each, around 8am"
scripts/agent_demo.sh
security/run_evidence.sh
```
