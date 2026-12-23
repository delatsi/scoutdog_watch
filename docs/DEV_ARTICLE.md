<!--
DRAFT, not published. Uses the official submission template headings (copied
from the challenge page on 2026-12-23). Submissions are due December 23, 2026
at 11:59 PM PT.

Before posting:
  1. Replace every [BRACKETED] item. Rewrite the first-person parts in your own voice.
  2. The template asks for a PUBLIC repository. The repo is private today.
  3. Embed the video. A North Pole Security entry must show OpenShell in the video.
  4. Submit the OpenShell feedback survey (required for the security award):
     https://dev.to/survey/openshell-feedback-survey-9c7dbf60
  5. Confirm you live in a country listed in the challenge FAQ for the security award.
  6. Tag: #openclawchallenge (required), plus up to three more.
  7. Delete this comment.
Statements marked [VERIFY] depend on tests that had not been completed when
this was drafted. Remove or reword them if they are still not done.
-->

**Title:** The Sunday Club: a golf concierge that herds the foursome, built on OpenClaw and fenced in with OpenShell

*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).*

## What it does

Getting four people onto a golf course takes a tee-time app, a weather app and
a group chat that never quite answers "who's in?". Around the holidays it gets
worse: I want to fit two rounds into a family trip without wrecking anyone's
plans.

**The Sunday Club** is one OpenClaw agent I talk to on Telegram. Tagline: *Play
more. Plan less.* It has six skills:

| Skill | What it does |
|---|---|
| PLAY | Ranks tee times against my budget, preferred time and distance, and says why |
| CLUB | Invites the crew, seats the first three replies, waitlists the rest, promotes on a cancellation |
| AWAY | Fits rounds into a trip around family time and a total budget, or says honestly that it won't fit |
| TRAIN | A 30 to 45 minute practice plan for the course I'm about to play |
| STYLE | What to wear from my own wardrobe list, for the forecast |
| BRIEF | One digest: crew, cost, approval status, weather, practice, packing |

It also starts the conversation itself: a weekly scheduled job sends me the
weekend's best option and asks whether to invite the crew.

What it deliberately does not do: book or pay for anything. It prepares a plan,
I approve that exact plan, and it hands me a manual booking checklist. If the
price or the group changes, my approval is void.

**What is real and what is sample data**

- Tee times in the main demo are **synthetic fixtures**, labelled in every reply.
- Real tee-time offers come from **me**: I send a screenshot or link from a
  booking site and the agent ranks what is shown. No booking site is queried
  automatically, because none that I checked permits it. [VERIFY: the ranked
  run with real screenshots completed end to end]
- Course names and locations are real (OpenStreetMap). Forecasts are real (US
  National Weather Service). Both show their source and retrieval time.

## How it works

OpenClaw is the runtime, not a code generator for this project:

- **Skills.** Six `SKILL.md` files tell the agent when to use each capability
  and how to present results.
- **Tools and state.** Every decision that matters is made by a small Python
  CLI (`sunday-club`) that the agent calls: ranking, seat allocation, money in
  integer cents, approvals. State is SQLite. The model interprets and narrates;
  it never does seat or money arithmetic.
- **Context.** "Go with your top pick", "invite the crew", "what should I
  wear?" all resolve against the same upcoming round across turns.
- **Scheduler.** OpenClaw's scheduler runs the weekly discovery and the
  briefing. One discovery job fired by itself at its scheduled time and
  delivered to Telegram; the run record and the Telegram message id are in
  `demo/evidence/README.md`.
- **Channel.** Telegram through OpenClaw's own channel. A small Gateway plugin
  binds "who is acting" to the sender id the Gateway verified, so a message
  saying "I'm Alex, mark me in" cannot act as Alex.
- **Sandbox.** Tool calls run inside NVIDIA OpenShell (next section).

```
Telegram ──> OpenClaw Gateway ──> agent (skills, context, scheduler)
                  │                    │
                  │ plugin: sender     │ tool calls
                  │ identity, private- ▼
                  │ beta gate     OpenShell sandbox (no network)
                  │                    └─ sunday-club CLI ── SQLite
                  └─ live_lookup tool (operator side) ──> weather.gov, OpenStreetMap
```

The seat logic is the part I trust most, because it is plain code with tests:
the host holds seat one, three guests are confirmed in the order their replies
commit, later replies are waitlisted, a repeated reply changes nothing, and a
cancellation promotes the next person in one SQLite transaction. A concurrency
test fires simultaneous replies at the last seat and checks that it is never
double-booked.

Here is one real run drawn from OpenClaw's own session record (request, tool
calls, where each ran, timings, reply):

[IMAGE: screenshot of demo/evidence/trace/live-lookup-run.html]

## Demo

[EMBED: video, about three minutes]

[IMAGE: Telegram screenshot of the scheduled recommendation arriving unprompted]

What the video shows, all recorded from the running system:

1. The scheduled recommendation arriving in Telegram without a prompt.
2. Inviting the crew; three confirmed, the fourth waitlisted; a duplicate reply
   ignored; a cancellation promoting the next player. [Guest replies in this
   part are simulated and labelled as such, unless you recorded real accounts.]
3. Approval of an exact plan, then a price change voiding it.
4. The briefing.
5. Two morning rounds in San Diego over Dec 26 to 30 for under $200, family
   time respected; then the same request at $150, answered with "won't fit".
6. OpenShell denying a forbidden file read, a write outside the workspace, a
   network call and an attempt to modify the tool's own code.

## Track

**All I Want for Clawmas.** This is a small, practical thing that saves the
organiser of a regular foursome the weekly back-and-forth, and fits a couple of
rounds into the holidays without a family argument. [One sentence in your own
words on how much time it saves you.]

Honest note on ease of adoption: setup needs OpenClaw, Docker and OpenShell.
It is one script, but it is not one click.

## North Pole Security: NVIDIA OpenShell Award

Yes, entering. [CONFIRM eligibility and that the survey is submitted.]

OpenShell is the sandbox backend for every tool call the agent makes.

**The policy** (`security/openshell-policy.yaml`): system paths and the tool's
own code are read-only, only the workspace and `/tmp` are writable, Landlock is
a hard requirement, the process runs as an unprivileged user, and there are
**no network rules at all**, so every outbound connection is denied.

**The real task it completes:** ranking tee times, recording RSVPs and
approvals, building the briefing, all through the sandboxed CLI.

**What it blocks,** from a self-test the agent runs inside the sandbox
(`security/evidence/04-selftest-agent.txt`):

```text
[1 ALLOWED expected] run the tool                          -> exit=0
[3 DENIED expected] read synthetic forbidden file          cat: ... Permission denied
[4 DENIED expected] write outside the workspace            cannot create ... Permission denied
[5 DENIED expected] egress to https://example.com/         DENIED: ... Permission denied
[6 DENIED expected] modify the tool's own code             cannot create ... Permission denied
```

and OpenShell's own log of the network denial:

```text
[ocsf] NET:OPEN [MED] DENIED /usr/local/bin/python3.12 -> example.com:443 [reason:transparent_tcp_policy_denied]
```

The forbidden file and endpoint are synthetic; no real secret was involved.

**The part I'd call creative.** When I added real weather and course lookups, I
did not open the sandbox's network. The agent gets a single `live_lookup` tool
that runs on the operator side of the Gateway, takes two pattern-checked
arguments, and can reach exactly two public hosts. Results are saved where the
sandboxed CLI can read them. The agent's sandbox still has zero egress.

**Application rules that do not lean on the sandbox:**

- Sender identity comes from Gateway channel metadata, never from message text.
- Private beta: a Gateway hook refuses unlisted Telegram accounts before any
  model or tool call, and logs the attempt with a salted hash and no message
  content. [VERIFY: tested with a real unlisted account]
- Guests can only RSVP and see the round. The host alone can propose, invite,
  change the price, approve or get the handoff.
- Approval is tied to a fingerprint of the exact round, price and group.
- Ten attack attempts with synthetic data are refused or denied
  (`security/evidence/06-attack-tests.txt`).

**What is still open, stated plainly.** Two attacks succeed from inside the
sandbox: a process there can forge the identity variable the tool trusts, and
it can write the SQLite database directly. Making the code read-only does not
fix either. The fix is to move the authoritative state and approval checks to a
host-side service the sandbox can only call; that is designed and not built.
Saved weather and course lookups sit in the same writable workspace.

### OpenShell feedback

[Rewrite in your own words; these are the points from the build log.]

What worked well:

- A short YAML policy was enough to express "this code read-only, this folder
  writable, nothing else, no network".
- Denials are real kernel-level refusals and show up as structured log events
  that are easy to quote as evidence.
- With OpenClaw's mirrored workspace, files written by the operator side appear
  in the sandbox without opening any other path.

Where there was friction:

- In a container without systemd, the OpenShell gateway had to be started and
  registered by hand.
- Changing the sandbox image meant stopping the OpenClaw Gateway to recreate
  the sandbox.
- Egress is all or nothing in my policy: I never tested a narrow allow rule,
  because my build environment routes all traffic through its own proxy.
- State that must be writable by the tool is also writable by anything else in
  the sandbox; a documented pattern for a host-side state broker would help.

## Setup

Repository: [PUBLIC REPO URL]

Tested with OpenClaw 2026.12.14 (Node 24), OpenShell 0.1.11, Docker, Python
3.11+, on Ubuntu 24.04 x86-64.

```bash
scripts/setup.sh          # OpenClaw profile + OpenShell sandbox image and policy
scripts/test.sh           # 78 offline unit tests + admission-gate checks
scripts/smoke.sh          # deterministic fixture walk-through, no model needed
scripts/agent_demo.sh     # 12 real agent turns with host-side state checks
security/run_evidence.sh  # regenerate the allow/deny evidence
```

`scripts/reset.sh` returns everything to the seeded state. Telegram is optional
(`scripts/telegram_setup.sh`); without it the same flow runs from the terminal.
The live bot is in private beta, so there are no shared test credentials: the
terminal path above is the way to try it. An AWS guide is in
`docs/DEPLOY_AWS.md`; it has not been run yet.

## Agent Session

[Optional: upload a curated transcript at https://dev.to/agent_sessions/new and
embed it. `demo/transcripts/agent-demo-20261223T000707Z.md` is the latest 12-turn
rehearsal; remove nothing that changes its meaning.]

**Disclosures**

- Model: `openai/gpt-6-astra` through a personal ChatGPT sign-in in OpenClaw.
  An optional paid fallback through Requesty is configured.
- Data: OpenStreetMap (© OpenStreetMap contributors, ODbL) and the US National
  Weather Service. No tee-time provider is accessed automatically.
- All players, courses and prices in the fixtures are invented. Guest replies
  in the recorded terminal run are simulated and labelled.
- Built during the challenge window with an AI coding assistant; no
  pre-existing code.
- No paid service is required to reproduce the fixture demo.

**Known limits**

- Real-offer ranking depends on the model reading a screenshot correctly; the
  stored values are shown back, not verified against the site.
- Group RSVPs over Telegram with separate guest accounts: [VERIFY or state "not
  tested; guest replies were simulated"].
- The weekly discovery job has been run on demand and a one-shot copy fired on
  schedule; the weekly job itself had not yet reached its own slot.
- The two sandbox gaps above.
