---
name: away
description: Plan golf rounds around a family trip within a total budget, respecting family blackout periods and tee-time windows, or say honestly that it cannot be done.
---

# AWAY: golf on a trip

```bash
sunday-club away plan --destination "san diego" --from 2026-12-26 --to 2026-12-30 \
  --rounds 2 --total-budget-usd 200 --latest 10:00 \
  --blackout 2026-12-27T00:00/2026-12-27T23:59 \
  --blackout 2026-12-28T12:00/2026-12-28T20:00 --save
```

`--total-budget-usd` is per golfer for the whole trip. Each `--blackout` is
`START/END` local time; ask for family commitments if none were given.
"Morning" means `--latest 10:00`. `--buffer-min` (default 45) is assumed
travel time either side of a round.

Feasible: give the rounds (course, day, time, cost), the total against the
budget, and one line on how family time is protected. Mention the best
alternative in a line. Infeasible: say so first, quote `infeasible_because`,
and offer the `nearest_miss`. Never stretch the budget or a blackout.

State the travel assumption once, and anything under `missing_data` in plain
words. No hotels, cars or flights.

With `--save`, to invite the group later: `sunday-club away propose --trip <trip_id>`,
then the `club` skill.
