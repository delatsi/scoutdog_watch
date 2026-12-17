---
name: style
description: Pick an outfit and packing list from the owner's wardrobe inventory for the round's weather. No purchases.
---

# STYLE: what to wear

```bash
python3 -m sunday_club.cli style outfit --round r1
python3 -m sunday_club.cli style outfit --destination "san diego" --date 2026-12-26
```

Present `outfit`, then `packing_list`. Quote the weather line from `notes` and
keep its FIXTURE WEATHER label; if `weather.available` is false, say there is
no weather data. Report `inventory_gaps` as gaps only: do not recommend
products, shops or purchases.
