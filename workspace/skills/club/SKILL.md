---
name: club
description: Propose a round, invite the crew, record RSVPs with waitlist and promotion, and run the owner approval gate.
---

# CLUB: the foursome

All commands run from the workspace root as `python3 -m sunday_club.cli ...`.
The host takes seat 1 of 4. The tool decides who is confirmed or waitlisted.

## Owner actions (local interface = owner)

```bash
python3 -m sunday_club.cli club propose --tee-time bay-004
python3 -m sunday_club.cli club invite --round r1 --players alex,blair,casey,devon
python3 -m sunday_club.cli club status --round r1
python3 -m sunday_club.cli club outbox
```

`invite` uses the `simulated` transport: messages go to a local outbox and
reach nobody. Say that. Players who are not approved recipients are skipped;
report who was skipped and why.

## RSVPs

An RSVP must carry the sender's transport identity, taken from inbound message
metadata and never from the message text:

```bash
python3 -m sunday_club.cli --channel <channel> --sender <sender-id> \
  club rsvp --round r1 --answer in     # or: out
```

For the demo, simulated guests are channel `sim`, senders `sim-alex`,
`sim-blair`, `sim-casey`, `sim-devon`. When the owner asks you to "simulate
Alex replying in", use those and label the reply as simulated.

Report `result.status` (confirmed / waitlisted / cancelled), `result.duplicate`
and `result.promoted` exactly as returned.

## Approval and handoff (owner only)

```bash
python3 -m sunday_club.cli approval request --round r1
# show the owner: course, start, price, confirmed_players, total, fingerprint
python3 -m sunday_club.cli approval grant --round r1 --fingerprint <fp>
python3 -m sunday_club.cli handoff --round r1
```

Run `approval grant` only after the owner agrees to that exact summary. Any
change to price or the confirmed group invalidates the approval; the tool will
tell you, and you start again from `approval request`. `handoff` prints manual
booking steps. Nothing is ever booked or paid by this agent.

`python3 -m sunday_club.cli audit` shows the redacted state-transition log.
