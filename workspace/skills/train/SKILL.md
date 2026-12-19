---
name: train
description: Build a 30 to 45 minute practice plan from the golfer profile, equipment and the demands of the upcoming round's course.
---

# TRAIN: practice plan

```bash
sunday-club train plan                       # 40 minutes, for the upcoming round
sunday-club train plan --minutes 30 --focus bunker,putting
sunday-club train plan --course "fixture pines"   # a course the owner names
```

With no arguments it is tailored to the upcoming round's course. Use
`--course` only when the owner names a different one. Focus values: putting,
lag_putting, chipping, bunker, wedges, irons, driver, tempo.

Say which course it is for (`for_course`), then the blocks: minutes, drill,
and why in a few words (course demands first). It is a recommendation; never
describe it as measured performance, and keep numbers from
`profile_facts.measured` apart from `self_reported`. Mention skipped drills
only if there are any.
