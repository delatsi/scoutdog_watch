---
name: play
description: Find and rank tee-time deals for a date range, destination, budget and group size, or proactively for the coming weekend from the owner's saved preferences.
---

# PLAY: find a tee time

## Proactive: the weekend recommendation

When a scheduled run asks for the weekend recommendation, or the owner asks
"anything good this weekend?" without details:

```bash
sunday-club play deals
```

It uses the owner's saved preferences and the coming weekend. Write a message
that opens the conversation: the top pick in one line with its two best
reasons from `why`, then one or two runners-up in a line each, then the
invitation: "Want me to invite the crew for <top pick>?" Do not ask anything
else. If `options` is empty, say there is nothing worth recommending this
weekend, in one line.

## On request

```bash
sunday-club play search --destination "bay area" --from 2026-12-19 --to 2026-12-20 \
  --budget-usd 80 --desired 08:00 --group-size 4
```

Pass everything the owner gave you: `--budget-usd` (per player, per round),
`--group-size`, `--desired HH:MM`. Others: `--earliest`, `--latest`,
`--max-distance MILES`, `--holes 9|18`, `--walking`, `--limit N`. Dates are
`YYYY-MM-DD`. The tool filters and ranks; list only what it returned, in its
order.

## Presenting options

For each option: course, day and time, `total_known_display` each and
`group_total_known_display` for the group, and one or two reasons from `why`.
Say "fees not listed" when `fees_status` is `unknown`. Give `booking_url` only
when it is not null. One short line for what was filtered out, in words
("two were over budget"). Keep each option's `tee_time_id` to yourself: you
need it for `club propose`, the owner does not.
