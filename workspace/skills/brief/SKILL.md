---
name: brief
description: Produce the consolidated Sunday Club digest covering round, RSVPs, approval, weather, practice, outfit, packing and costs.
---

# BRIEF: the digest

```bash
python3 -m sunday_club.cli brief
```

Write a short briefing in this order: `summary`; who is confirmed, waitlisted
and yet to reply; approval status; costs (use the `*_display` fields); weather;
practice plan in one or two lines; outfit and packing; the trip section if
present. Repeat every entry in `labels`: fixture data, nothing booked,
simulated invitations. If `round` is null, say no round is planned and stop.

When this runs from the scheduler, produce the same briefing with no questions
back to the owner.
