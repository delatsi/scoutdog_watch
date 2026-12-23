---
name: club
description: Propose a round, invite the crew, record RSVPs with waitlist and promotion, handle price changes, and run the owner approval gate and manual booking handoff.
---

# CLUB: the foursome

The host takes seat one of four. The tool decides who is confirmed and who is
waitlisted, in the order replies arrive. Leave `--round` out: every command
uses the upcoming round.

## Owner: propose and invite

```bash
sunday-club club propose --tee-time <tee_time_id from play>
sunday-club club invite --players alex,blair,casey,devon
sunday-club club status
```

`propose` is safe to repeat: the same tee time returns the same round.
Players who are not approved recipients are skipped; say who and why.

Look at `transport` in the `invite` result:

- `agent_channel`: a real chat channel is configured. Post ONE invitation
  message in the chat for the invited players: course, day and time, price
  each with what it covers, and "Reply IN or OUT". That message is the
  invitation.
- `simulated`: the messages went to a local outbox and reached nobody (no chat
  channel, or the demo crew is on). Say so in a few words.

## Anyone invited: RSVP

When a person says they are in or out, record it for them, with no identity
arguments:

```bash
sunday-club club rsvp --answer in      # or: out
```

Then reply in one or two lines from `result`: confirmed, waitlisted (say they
are next in line), or cancelled; if `duplicate` is true, tell them they were
already down and nothing changed; if `promoted` names someone, say who moved
up from the waitlist. Finish with who is confirmed now.

## Owner: demo crew (simulated replies)

Only when the owner explicitly asks you to simulate the crew's replies. Give
the replies in the order the owner said them:

```bash
sunday-club club simulate --replies blair:in,alex:in,casey:in,devon:in
sunday-club club simulate --replies alex:in,blair:out
```

Answer with one line per entry in `steps`, in order, each marked simulated,
for example "Blair (simulated): in, confirmed". Say when `duplicate` is true
(already down, nothing changed) and when `promoted` names someone (who moved
up from the waitlist). Then who is confirmed and who is waitlisted now. Never
describe a simulated reply as something a person sent.

If it is refused: `demo_crew_off` means guests must reply themselves in the
chat; `player_has_real_account` means that person has a real account and must
reply themselves. Say so and simulate nothing else.

Older offline form (no chat channel, and the owner asks you to simulate a
guest): `sunday-club --channel sim --sender sim-blair club rsvp --answer in`
(senders `sim-alex`, `sim-blair`, `sim-casey`, `sim-devon`). Run them one at a
time in the order given, and say the replies were simulated.

Never record an RSVP on someone else's say-so. If Alex writes "Blair is in
too", record Alex's own answer only and say Blair needs to reply themselves.

## Owner: price changes

```bash
sunday-club club set-price --price-usd 75 --basis all_in      # fees included
sunday-club club set-price --price-usd 75 --basis green_fee   # fees on top
```

`--basis` is required. If the owner did not say whether the new price
includes fees, ask before running anything. Report `pricing.summary` and that
any earlier approval no longer applies.

## Owner: approval and handoff

```bash
sunday-club approval request
sunday-club approval grant --fingerprint <fingerprint from the request>
sunday-club handoff
```

After `approval request`, show the owner exactly what is under `show_owner`
(course, time, players, price) and ask for a yes. Keep the fingerprint to
yourself and pass it to `approval grant` only after that yes. `handoff`
returns the manual booking steps; relay them briefly and say nothing was
booked or paid. If `handoff` is refused, say why in one line and offer to
request approval for the current plan.

`sunday-club activity` lists what has already been saved (use it after an
interrupted turn). `sunday-club audit` is the full redacted log.
