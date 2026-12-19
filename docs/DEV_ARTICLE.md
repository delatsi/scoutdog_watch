# DEV article skeleton

> Not published. Check the official submission template on the challenge page
> immediately before posting and copy its headings over these.
> Challenge: https://dev.to/challenges/openclaw-2026-12-16
> Submissions due December 23, 2026 11:59 PM PT (verified on the challenge page
> 2026-12-17). Target: December 20.

**Title:** I built an autonomous golf concierge with OpenClaw, and gave it boundaries with NVIDIA OpenShell

**Tags:** `#openclawchallenge` (required), plus up to three more

**Track:** All I Want for Clawmas (one main track per project). Sponsor track
(North Pole Security) also applies: the demo video must show OpenShell in
action, the OpenShell feedback survey must be submitted, and the award is
limited to residents of the countries listed in the FAQ. `[CONFIRM eligibility]`

---

## Why I built this

`[2-3 sentences, first person: the weekly "who's in?" group-chat problem, tee
times across several apps, and trying to fit golf into a family trip.]`

## What it does

The Sunday Club is one OpenClaw agent with six skills: PLAY, CLUB, AWAY,
TRAIN, STYLE, BRIEF. `[one line each; reuse the table in README.md]`

Be explicit: tee times and weather are synthetic fixtures, invitations are
simulated, and nothing is booked or paid for.

## Demo

`[EMBED: video link, 3 minutes]`

`[SCREENSHOT: agent reply with the ranked options and the FIXTURE label]`

## Where OpenClaw fits

- Runs the agent and picks the skill: `workspace/skills/*/SKILL.md`
- Calls the tool: `[EVIDENCE: excerpt from demo/transcripts/agent-demo-*.md]`
- Keeps context across turns ("go with your top-ranked option")
- Runs the schedule: `[EVIDENCE: demo/evidence/scheduled-brief-run.json, status ok]`
- Routes tool execution into OpenShell: `[EVIDENCE: security/evidence/01-openclaw-sandbox-explain.txt]`

## Architecture

`[diagram from docs/ARCHITECTURE.md]`

The split that made this work: the model interprets and narrates; code decides
seats, money and approvals. `[short example: four concurrent RSVPs, one seat
left, SQLite BEGIN IMMEDIATE, test output]`

## Security

- The policy: `[CODE: security/openshell-policy.yaml]`
- What was allowed and what was denied:
  `[EVIDENCE: security/evidence/04-selftest-agent.txt]`
- OpenShell's own log line:
  `[EVIDENCE: security/evidence/05-openshell-denial-events.txt]`
- Application gates that do not rely on the sandbox: owner approval bound to a
  fingerprint, known identities only, no booking or payment command.
- What is still trusted: `[summarise docs/SECURITY.md section 3]`

## Try it yourself

`[repo URL]`, then the Setup and Run sections of the README. No shared
credentials: bring your own Requesty key (free-tier models are enough).

```bash
scripts/setup.sh && scripts/test.sh && scripts/smoke.sh && scripts/agent_demo.sh
```

## Limitations and next steps

- Fixture provider only; a live source needs an authorized API and a narrow
  egress rule.
- Telegram is built and unit-tested but not yet run against a live bot; in the recorded local run, invitations and guest replies are simulated.
- The agent can still write the state database from inside the sandbox; see docs/SECURITY.md (B1, B2).
- No bookings or payments, by design.
- Free-tier model: slower and occasionally loose with phrasing; the tool
  output is authoritative. `[note anything else from BUILD_STATUS.md]`
