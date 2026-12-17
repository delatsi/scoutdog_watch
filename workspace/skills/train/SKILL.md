---
name: train
description: Build a 30 to 45 minute practice plan from the golfer profile, equipment and the upcoming course's demands.
---

# TRAIN: practice plan

```bash
python3 -m sunday_club.cli train plan --minutes 40
python3 -m sunday_club.cli train plan --minutes 30 --focus bunker,putting --round r1
```

Without `--round` it uses the latest proposed round's course traits. Focus
values: putting, lag_putting, chipping, bunker, wedges, irons, driver, tempo.

Present the `blocks` in order with minutes and the `why` for each. The plan is
a recommendation. Keep `profile_facts.measured` (numbers from the profile file)
separate from `self_reported`, and never describe a recommendation as a
measured result. Mention `skipped` drills and the reason.
