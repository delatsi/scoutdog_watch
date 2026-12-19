---
name: style
description: Pick an outfit and packing list from the owner's wardrobe inventory for the upcoming round's weather. No purchases.
---

# STYLE: what to wear

```bash
sunday-club style outfit                                   # the upcoming round
sunday-club style outfit --course "coastal mesa" --date 2026-12-26
sunday-club style outfit --destination "san diego" --date 2026-12-26
```

With no arguments it uses the upcoming round's place and date. Give the
weather in one line, the outfit, then what to pack. If `weather.available` is
false, say there is no weather on file and that this is a mild-day default.
Report `inventory_gaps` as gaps only: never recommend products or shops.
