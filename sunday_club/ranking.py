"""Feasibility filtering and transparent, integer-only ranking for PLAY/AWAY."""
from __future__ import annotations

import re

from dataclasses import dataclass
from datetime import time

from . import util
from .providers.base import TeeTime


@dataclass(frozen=True)
class Criteria:
    budget_cents: int | None = None       # per player, per round
    earliest: time | None = None
    latest: time | None = None
    desired: time | None = None
    max_distance_miles: float | None = None
    group_size: int = 1
    holes: int | None = None
    walking: bool = False                 # require walking allowed


def minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def rejections(t: TeeTime, c: Criteria) -> list[str]:
    """Reasons this tee time cannot be used. Empty list = feasible."""
    out = []
    total = t.total_cents()
    if total is None:
        out.append("missing_price")
    elif c.budget_cents is not None and total > c.budget_cents:
        out.append("over_budget")
    start = t.start_at.timetz().replace(tzinfo=None)
    if c.earliest and start < c.earliest:
        out.append("before_window")
    if c.latest and start > c.latest:
        out.append("after_window")
    real = t.data_status != "fixture"   # real pages often omit fields; flag, do not guess
    if c.max_distance_miles is not None:
        if t.distance_miles is None:
            if not real:
                out.append("distance_unknown")
        elif t.distance_miles > c.max_distance_miles:
            out.append("too_far")
    if t.players_listed is None:
        if not real:
            out.append("seats_unknown")
    elif t.players_listed < c.group_size:
        out.append("not_enough_listed_seats")
    if c.holes and t.holes is not None and t.holes != c.holes:
        out.append("wrong_hole_count")
    if c.walking and t.walking_allowed is not True:
        out.append("walking_not_confirmed")
    return out


def score(t: TeeTime, c: Criteria) -> tuple[int, list[str]]:
    """Integer score (higher is better) with the reasons that produced it."""
    pts, why = 0, []
    total = t.total_cents()
    if c.budget_cents:
        saved = c.budget_cents - total
        p = min(40, saved * 40 // c.budget_cents)
        pts += p
        why.append(f"+{p} price: {util.cents_to_usd(total)} per player is "
                   f"{util.cents_to_usd(saved)} under the {util.cents_to_usd(c.budget_cents)} budget")
    else:
        p = max(0, 40 - total // 500)
        pts += p
        why.append(f"+{p} price: {util.cents_to_usd(total)} per player (no budget given)")
    if c.desired:
        gap = abs(minutes(t.start_at.timetz().replace(tzinfo=None)) - minutes(c.desired))
        p = max(0, 30 - gap // 6)
        pts += p
        why.append(f"+{p} time: starts {gap} min from the desired {c.desired.strftime('%H:%M')}")
    if t.distance_miles is not None:
        p = max(0, 15 - int(t.distance_miles) // 2)
        pts += p
        why.append(f"+{p} distance: {t.distance_miles} mi")
    if t.rating is not None:
        p = t.rating * 15 // 50
        pts += p
        why.append(f"+{p} rating: {t.rating / 10:.1f}/5 (fixture value)")
    if t.fees_cents is None:
        pts -= 3
        why.append("-3 fees unknown: total may be higher than shown")
    return pts, why


def describe(t: TeeTime) -> dict:
    """JSON form with provenance. Never claims availability."""
    total = t.total_cents()
    return {
        "tee_time_id": t.id,
        "course_name": t.course_name,
        "destination": t.destination,
        "start_at": t.start_at.isoformat(),
        "timezone": util.TZ_NAME,
        "holes": t.holes,
        "players_listed": t.players_listed,
        "price_cents": t.price_cents,
        "fees_cents": t.fees_cents,
        "fees_status": "known" if t.fees_cents is not None else "unknown",
        "total_known_cents": total,
        "total_known_display": util.cents_to_usd(total),
        "price_basis": t.price_basis,
        "distance_miles": t.distance_miles,
        "walking_allowed": t.walking_allowed,
        "course_traits": list(t.course_traits),
        "booking_url": t.booking_url,
        "notes": t.notes,
        "source": t.source,
        "observed_at": t.observed_at,
        "data_status": t.data_status,
        "availability": ("NOT ASSERTED: fixture data, synthetic and unverified"
                         if t.data_status == "fixture"
                         else "as listed by source at observed_at; unconfirmed"),
        "flags": list(t.flags),
        "confirm_before_booking": _unknowns(t),
    }


def _unknowns(t: TeeTime) -> list[str]:
    """What the source did not show. Listed for the user; never filled in."""
    if t.data_status == "fixture":
        return []
    out = ["availability and price may have changed since observed_at"]
    if t.fees_cents is None:
        out.append("fees were not shown; the total may be higher")
    if t.players_listed is None:
        out.append("player count was not shown; confirm it fits the group")
    if t.holes is None:
        out.append("number of holes was not shown")
    if t.distance_miles is None:
        out.append("distance is unknown")
    if t.booking_url is None:
        out.append("no page link was supplied; find the offer again in the app or site")
    return out


def plain(reason: str) -> str:
    """'+30 time: starts 0 min from the desired 08:00' -> the text after the colon for user-facing text."""
    m = re.match(r"^[+-]?\d+\s+\w+:\s+(.*)$", reason)
    return m.group(1) if m else reason


def rank(tee_times: list[TeeTime], c: Criteria, limit: int = 5) -> dict:
    feasible, excluded = [], {}
    for t in tee_times:
        why_not = rejections(t, c)
        if why_not:
            for r in why_not:
                excluded[r] = excluded.get(r, 0) + 1
            continue
        pts, why = score(t, c)
        feasible.append((pts, t, why))
    feasible.sort(key=lambda x: (-x[0], x[1].total_cents(), x[1].start_at, x[1].id))
    options = []
    for i, (pts, t, why) in enumerate(feasible[:limit], 1):
        d = describe(t)
        group_total = t.total_cents() * c.group_size
        d.update(rank=i, score=pts, reasons=why, why=[plain(r) for r in why],
                 group_size=c.group_size,
                 group_total_known_cents=group_total,
                 group_total_known_display=util.cents_to_usd(group_total))
        options.append(d)
    return {
        "considered": len(tee_times),
        "feasible": len(feasible),
        "excluded_by_reason": dict(sorted(excluded.items())),
        "options": options,
    }
