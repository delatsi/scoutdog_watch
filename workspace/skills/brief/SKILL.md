---
name: brief
description: Produce the consolidated Sunday Club game-day briefing covering round, RSVPs, approval, costs, weather, practice, outfit and packing.
---

# BRIEF: the game-day briefing

```bash
sunday-club brief
```

One message, in this order, each a line or two: the round (course, day,
time); who is in, who is waiting, who has not replied; approval status and
what is needed next; cost (`costs.summary`); weather; practice in one line;
outfit and what to pack, with any gap; the trip, if one is saved. If `round`
is null, say no round is planned and offer to look for one.

From the scheduler: same briefing, no questions back.
