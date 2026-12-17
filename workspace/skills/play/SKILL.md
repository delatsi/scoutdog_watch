---
name: play
description: Find and rank tee-time deals for a date range, destination, budget and group size using the Sunday Club tool.
---

# PLAY: find a tee time

Use when the owner asks for golf options, deals, or "what can we play this weekend".

Run from the workspace root:

```bash
python3 -m sunday_club.cli play search \
  --destination "bay area" --from 2026-12-19 --to 2026-12-20 \
  --budget-usd 80 --desired 08:00 --group-size 4
```

Always pass what the owner gave you: `--budget-usd` when they name a price
limit, `--group-size` when they name a head count, `--desired` when they name a
time. The tool filters and ranks; do not filter, re-rank or total anything
yourself. Only list options the tool returned, in the tool's order.

Options: `--earliest HH:MM`, `--latest HH:MM`, `--max-distance MILES`,
`--holes 9|18`, `--walking`, `--limit N`. `--budget-usd` is per player per round.
Dates are `YYYY-MM-DD`; resolve "this weekend" yourself before calling.
Defaults for the owner are in `config/preferences.example.json`.

Present the top options with: course, start time, `total_known_display` (per
player), `group_total_known_display` (whole group), the
`reasons` list (the tool's own ranking explanation), and any `flags`. State
`fees_status` when it is `unknown`. Give `booking_url` only when it is not null.

Always include the tool's `label`: results are FIXTURE DATA and availability is
not asserted. Mention `excluded_by_reason` in one line so the owner knows what
was filtered out. If `options` is empty, say so; do not invent alternatives.

To act on an option, hand its `tee_time_id` to the `club` skill.
