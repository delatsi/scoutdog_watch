"""TRAIN: a 30-45 minute practice plan from the golfer profile.

Everything here is a recommendation. Numbers copied from the profile are
labelled as measured or self-reported exactly as the profile labels them.
"""
from __future__ import annotations

from . import util
from .util import AppError

# (focus, needs equipment, drill, what it trains)
DRILLS = [
    ("putting", "putter", "Gate drill from 4 ft, then 3-6-9 ft ladder", "start line and short putts"),
    ("lag_putting", "putter", "Lag putts to a 3 ft circle from 25, 35, 45 ft", "distance control"),
    ("chipping", "wedge", "Landing-spot chips to a towel, 3 trajectories", "contact and rollout"),
    ("bunker", "wedge", "Line-in-the-sand entry drill, then 10 shots to a flag", "sand entry point"),
    ("wedges", "wedge", "Clock-system wedges at 40/60/80 yd", "partial-swing distances"),
    ("irons", "irons", "Alignment-stick 9-shot window with a mid iron", "start direction"),
    ("driver", "driver", "Fairway-finder: 10 drives between two targets, score hits", "tee-shot dispersion"),
    ("tempo", None, "Feet-together half swings, count 3:1 tempo", "sequencing"),
]
TRAIT_FOCUS = {
    "fast_greens": "lag_putting", "tight_fairways": "driver", "bunkers": "bunker",
    "windy": "irons", "small_greens": "chipping", "forced_carries": "irons",
    "long": "driver", "elevation": "wedges",
}


def plan(profile: dict, minutes: int = 40, focus: list[str] | None = None,
         course_traits: list[str] | None = None) -> dict:
    util.check_int(minutes, "minutes", 30, 45)
    equipment = set(profile.get("equipment", []))
    known = {d[0] for d in DRILLS}
    order: list[tuple[str, str]] = []
    for f in focus or []:
        if f not in known:
            raise AppError("unknown_focus", f"unknown focus {f!r}", allowed=sorted(known))
        order.append((f, "requested focus"))
    for trait in course_traits or []:
        if trait in TRAIT_FOCUS:
            order.append((TRAIT_FOCUS[trait], f"course demand: {trait} (fixture course data)"))
    for f in profile.get("focus_areas", []):
        if f in known:
            order.append((f, "focus area in your profile (self-reported)"))
    order.append(("tempo", "general warm-up"))

    seen, picked, skipped = set(), [], []
    for f, why in order:
        if f in seen:
            continue
        seen.add(f)
        drill = next(d for d in DRILLS if d[0] == f)
        if drill[1] and drill[1] not in equipment:
            skipped.append({"focus": f, "reason": f"needs {drill[1]}, not in your equipment list"})
            continue
        picked.append((drill, why))
    picked = picked[:4]
    if not picked:
        raise AppError("no_drills", "no drill matches the available equipment")

    warmup = 5
    remaining = minutes - warmup
    base, extra = divmod(remaining, len(picked))
    blocks = [{"minutes": warmup, "focus": "warm_up",
               "drill": "Dynamic stretch, then 10 easy half swings", "why": "injury prevention"}]
    for i, (drill, why) in enumerate(picked):
        blocks.append({"minutes": base + (1 if i < extra else 0), "focus": drill[0],
                       "drill": drill[2], "trains": drill[3], "why": why})
    return {
        "kind": "RECOMMENDATION: a suggested plan, not a performance measurement",
        "golfer": profile.get("name"),
        "total_minutes": sum(b["minutes"] for b in blocks),
        "blocks": blocks,
        "skipped": skipped,
        "profile_facts": {
            "measured": profile.get("measured", {}),
            "self_reported": profile.get("self_reported", {}),
            "note": "measured values come from the profile file as entered by the golfer; "
                    "this tool measured nothing.",
        },
    }
