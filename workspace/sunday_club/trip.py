"""AWAY: pick non-overlapping rounds for a golf trip within a total budget."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from itertools import combinations

from . import ranking, util
from .providers.base import TeeTime
from .util import AppError

ROUND_MINUTES = {18: 270, 9: 135}
MAX_CANDIDATES = 40


def parse_blackout(text: str) -> tuple:
    """'2026-12-27T12:00/2026-12-27T20:00' -> (start, end)."""
    try:
        a, b = text.split("/")
    except ValueError:
        raise AppError("invalid_blackout", f"blackout must be START/END: {text!r}")
    start, end = util.parse_dt(a), util.parse_dt(b)
    if end <= start:
        raise AppError("invalid_blackout", f"blackout ends before it starts: {text!r}")
    return start, end


def _window(t: TeeTime, buffer_min: int) -> tuple:
    play = ROUND_MINUTES.get(t.holes, 270)
    return (t.start_at - timedelta(minutes=buffer_min),
            t.start_at + timedelta(minutes=play + buffer_min))


def _overlaps(a: tuple, b: tuple) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def plan(tee_times: list[TeeTime], *, rounds: int, total_budget_cents: int,
         criteria: ranking.Criteria, blackouts: list[tuple], buffer_min: int = 45,
         alternatives: int = 2) -> dict:
    util.check_int(rounds, "rounds", 1, 4)
    util.check_int(total_budget_cents, "total budget (cents)", 0, 10_000_000)
    util.check_int(buffer_min, "buffer minutes", 0, 240)
    # Per-round budget can never exceed the trip total.
    crit = replace(criteria, budget_cents=total_budget_cents)
    excluded: dict[str, int] = {}
    missing = []
    cands = []
    for t in tee_times:
        why_not = ranking.rejections(t, crit)
        win = _window(t, buffer_min)
        if any(_overlaps(win, b) for b in blackouts):
            why_not.append("family_blackout")
        if "missing_price" in why_not:
            missing.append(t.id)
        if why_not:
            for r in why_not:
                excluded[r] = excluded.get(r, 0) + 1
            continue
        pts, why = ranking.score(t, replace(crit, budget_cents=total_budget_cents // rounds or 1))
        cands.append((pts, t, why, win))
    cands.sort(key=lambda c: (-c[0], c[1].total_cents(), c[1].start_at, c[1].id))
    cands = cands[:MAX_CANDIDATES]

    def compatible(combo) -> bool:
        days = {c[1].start_at.date() for c in combo}
        if len(days) < len(combo):       # assumption: at most one round per day
            return False
        return not any(_overlaps(a[3], b[3]) for a, b in combinations(combo, 2))

    schedulable = [c for c in combinations(cands, rounds) if compatible(c)]
    within = [c for c in schedulable if sum(x[1].total_cents() for x in c) <= total_budget_cents]
    key = lambda c: (-sum(x[0] for x in c), sum(x[1].total_cents() for x in c),
                     [x[1].id for x in sorted(c, key=lambda x: x[1].start_at)])
    within.sort(key=key)

    def render(combo) -> dict:
        ordered = sorted(combo, key=lambda x: x[1].start_at)
        total = sum(x[1].total_cents() for x in ordered)
        items = []
        for pts, t, why, win in ordered:
            d = ranking.describe(t)
            d.update(score=pts, reasons=why,
                     blocked_from=win[0].isoformat(), blocked_until=win[1].isoformat())
            items.append(d)
        return {
            "rounds": items,
            "total_known_cents_per_golfer": total,
            "total_known_display": util.cents_to_usd(total),
            "under_budget_by_display": util.cents_to_usd(total_budget_cents - total),
            "fees_complete": all(x[1].fees_cents is not None for x in ordered),
        }

    assumptions = [
        f"Each 18-hole round is assumed to take {ROUND_MINUTES[18]} minutes.",
        f"A {buffer_min}-minute travel buffer is assumed before and after each round; "
        "real drive times were not looked up.",
        "At most one round per day.",
        "Prices and tee times are fixture data and are not confirmed available.",
        "Hotel, rental car, flights and loyalty bookings are out of scope.",
    ]
    out = {
        "request": {"rounds": rounds, "total_budget_cents_per_golfer": total_budget_cents,
                    "total_budget_display": util.cents_to_usd(total_budget_cents),
                    "blackouts": [[a.isoformat(), b.isoformat()] for a, b in blackouts],
                    "buffer_minutes": buffer_min},
        "considered": len(tee_times),
        "usable_tee_times": len(cands),
        "excluded_by_reason": dict(sorted(excluded.items())),
        "missing_data": {"tee_times_without_price": sorted(missing)},
        "assumptions": assumptions,
    }
    if within:
        out["feasible"] = True
        out["itinerary"] = render(within[0])
        out["alternatives"] = [render(c) for c in within[1:1 + alternatives]]
        return out

    out["feasible"] = False
    out["itinerary"] = None
    reasons = []
    if len(cands) < rounds:
        reasons.append(f"only {len(cands)} tee time(s) pass the filters; {rounds} needed")
    elif not schedulable:
        reasons.append("no combination fits on separate days without overlapping")
    else:
        cheapest = min(schedulable, key=lambda c: sum(x[1].total_cents() for x in c))
        need = sum(x[1].total_cents() for x in cheapest)
        reasons.append(
            f"cheapest schedulable combination costs {util.cents_to_usd(need)} per golfer, "
            f"{util.cents_to_usd(need - total_budget_cents)} over the "
            f"{util.cents_to_usd(total_budget_cents)} budget")
        out["nearest_miss"] = render(cheapest)
    out["infeasible_because"] = reasons
    return out
