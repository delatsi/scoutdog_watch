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

Run it exactly like that, with no dates or other options: the tool works out
the coming weekend itself (its calendar can differ from the date you think it
is). It uses the owner's saved preferences. Write a message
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

## Real offers (live path)

No tee-time site is queried automatically: none permits it. Real offers come
from the owner, who looked at a real booking page.

**When the owner sends real offers** (a booking-page link with what it shows,
pasted text, or a screenshot), record exactly what is shown and nothing else:

```bash
sunday-club play import --offers '[{"course_name":"<as shown>","date":"YYYY-MM-DD","time":"HH:MM","price_usd":"<as shown>","fees_usd":"<only if shown>","fees_included":true,"holes":18,"players":4,"source_name":"<site name>","url":"https://<page the owner saw>","supplied_as":"screenshot"}]'
```

- Leave out any field the page did not show (`fees_usd`, `fees_included`,
  `holes`, `players`). Never guess a price, fee, seat count or time. If you
  cannot read a value in a screenshot, ask the owner for it.
- `url`: include the page link when the owner gave one. A phone-app screenshot
  has none: leave `url` out and set `"supplied_as":"app screenshot"`. For pasted
  text without a link, ask for the link.
- Reading a screenshot: take the course name, time, price, distance (as
  `distance_miles`) and source name exactly as shown. "Rate is inclusive of ...
  fee" means `"fees_included": true`. A time range ("1:24PM - 1:33PM"): use the
  first time and put the range in `notes`. Use 24-hour `HH:MM`.
- The date must be certain. If it is cut off ("Sun, Dec…") or missing, show the
  owner what you read, with prices, and ask only for the date. Do not use the
  real-offers notice yet, and do not call anything recorded.
- Once you have the date, always run `play import` and then `play deals --source
  supplied`. Your reply comes from that result, never from your own reading of
  the picture. If nothing fits the owner's saved preferences, say why in a few
  words ("all four are afternoon times and over 50 miles away") and offer one
  wider search, for example:
  `sunday-club play search --provider supplied --destination "bay area" --from D --to D --latest 15:00 --max-distance 75 --group-size 4`
- You cannot open links. Do not say you checked a page.

Then rank with the owner's preferences:

```bash
sunday-club play deals --source supplied            # the coming weekend
sunday-club play deals --source supplied --from YYYY-MM-DD --to YYYY-MM-DD
```

Present options as above, plus for each: where it was seen (`source`), when
(`observed_at`, as a clock time), and the page link. If `confirm_before_booking`
lists anything, say it in a few words ("fees not shown", "player count not
shown"). End the reply with this notice instead of the sample-data one:
`Real offers you supplied; price and availability can change before you book. Nothing is booked.`

**When the owner asks what real courses are nearby**, call the `live_lookup`
tool with `kind: "courses"`, then `sunday-club play courses`. These are real
course names and distances from OpenStreetMap. Say plainly that this list has
no tee times or prices, and offer: "Send me what you see on a booking page and
I'll rank it."

**Real weather** for a real course and date: `live_lookup` with
`kind: "weather"`, `course`, `date`; then `sunday-club weather show --course
"<name>" --date YYYY-MM-DD`. Give the forecast with "National Weather Service,
retrieved <time>". If it says the date is outside the forecast range, say so.
After a lookup, `style outfit --course "<name>" --date ...` and `brief` use that
forecast automatically.
