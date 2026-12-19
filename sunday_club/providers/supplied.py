"""Offers the user saw on a real booking page and passed to us.

Nothing here is fetched: every row is what the user (or the agent reading the
user's screenshot or pasted text) reported, with the page it came from. Values
that were not shown stay unknown and are never filled in.
"""
from __future__ import annotations

import json
from datetime import date

from .. import util
from .base import TeeTime, sanitize_text


class SuppliedProvider:
    name = "supplied"

    def __init__(self, conn):
        self.conn = conn

    def _load(self, row) -> TeeTime:
        r = json.loads(row["offer"])
        flags = list(r.get("flags", []))
        name, bad = sanitize_text(r["course_name"])
        notes, bad2 = sanitize_text(r.get("notes"))
        if bad or bad2:
            flags.append("provider_text_withheld")
        basis = ("price includes fees (as shown on the source page)" if r.get("fees_included")
                 else "displayed price per player; fees listed separately when shown")
        return TeeTime(
            id=row["id"], course_name=name, destination=r["destination"],
            start_at=util.parse_dt(r["start_at"]), holes=r.get("holes"),
            players_listed=r.get("players"), price_cents=r.get("price_cents"),
            fees_cents=0 if r.get("fees_included") else r.get("fees_cents"), price_basis=basis,
            distance_miles=r.get("distance_miles"), walking_allowed=r.get("walking_allowed"),
            rating=None, booking_url=r.get("url"), course_traits=(), notes=notes,
            source=r["source_name"], observed_at=r["observed_at"],
            data_status="user-supplied", flags=tuple(sorted(set(flags))),
        )

    def all(self) -> list[TeeTime]:
        rows = self.conn.execute("SELECT * FROM supplied_offers ORDER BY id").fetchall()
        return [self._load(r) for r in rows]

    def search(self, destination: str, date_from: date, date_to: date) -> list[TeeTime]:
        want = destination.strip().lower()
        return sorted((t for t in self.all() if t.destination.lower() == want
                       and date_from <= t.start_at.date() <= date_to),
                      key=lambda t: (t.start_at, t.id))

    def get(self, tee_time_id: str) -> TeeTime | None:
        row = self.conn.execute("SELECT * FROM supplied_offers WHERE id = ?", (tee_time_id,)).fetchone()
        return self._load(row) if row else None

    def find_course(self, name: str, day: date | None = None) -> TeeTime | None:
        want = " ".join(name.lower().split())
        rows = [t for t in self.all() if want and want in t.course_name.lower()]
        on_day = [t for t in rows if day and t.start_at.date() == day]
        return (on_day or rows or [None])[0]

    def destinations(self) -> list[str]:
        return sorted({t.destination for t in self.all()})
