---
name: away
description: Plan golf rounds around a family trip within a total budget, respecting blackout periods and tee-time windows.
---

# AWAY: golf on a trip

```bash
python3 -m sunday_club.cli away plan \
  --destination "san diego" --from 2026-12-26 --to 2026-12-30 \
  --rounds 2 --total-budget-usd 200 --latest 10:00 \
  --blackout 2026-12-27T00:00/2026-12-27T23:59 \
  --blackout 2026-12-28T12:00/2026-12-28T20:00 \
  --save
```

`--total-budget-usd` is per golfer for the whole trip. Each `--blackout` is
`START/END` in local time (America/Los_Angeles); ask the owner for family
commitments if they have not given them. "Morning" means `--latest 10:00`
unless the owner says otherwise. `--buffer-min` (default 45) is the assumed
travel time either side of a round.

If `feasible` is true: present `itinerary.rounds` (course, start, cost),
`itinerary.total_known_display`, then `alternatives` briefly. If false: say it
is infeasible, quote `infeasible_because`, and show `nearest_miss` if present.
Never stretch the budget or a blackout to make a plan work.

Always list the `assumptions` and anything under `missing_data`. Fixture data;
an unconfirmed plan. No hotel, car, flight or loyalty bookings.

With `--save` the result has a `trip_id`. To invite the group, turn it into
rounds and continue with the `club` skill:

```bash
python3 -m sunday_club.cli away propose --trip t1
```
