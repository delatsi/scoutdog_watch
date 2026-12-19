"""Deterministic fixture provider backed by fixtures/tee_times.json.

Fixture rows are synthetic. They are never evidence that a tee time exists or
is available, and every record says so.
"""
from __future__ import annotations

import json
from datetime import date

from .. import util
from .base import TeeTime, sanitize_text

_URL_OK = ("https://example.com/", "https://example.org/")


class FixtureProvider:
    name = "fixture"

    def __init__(self, path=None):
        self.path = path or util.fixtures_dir() / "tee_times.json"
        raw = json.loads(self.path.read_text())
        self.source = raw["source"]
        self.observed_at = raw["observed_at"]
        self._rows = [self._load(r) for r in raw["tee_times"]]

    def _load(self, r: dict) -> TeeTime:
        flags = []
        notes, suppressed = sanitize_text(r.get("notes"))
        if suppressed:
            flags.append("provider_text_withheld")
        name, name_suppressed = sanitize_text(r["course_name"])
        if name_suppressed:
            flags.append("provider_text_withheld")
        price = r.get("price_cents")
        if not isinstance(price, int) or isinstance(price, bool) or price < 0:
            price = None
            flags.append("missing_price")
        fees = r.get("fees_cents")
        if not isinstance(fees, int) or isinstance(fees, bool) or fees < 0:
            fees = None
            flags.append("fees_unknown")
        url = r.get("booking_url")
        if url is not None and not (isinstance(url, str) and url.startswith(_URL_OK)):
            url = None
            flags.append("booking_url_rejected")
        seats = r.get("players_listed")
        if not isinstance(seats, int) or isinstance(seats, bool):
            seats = None
            flags.append("seats_unknown")
        return TeeTime(
            id=r["id"], course_name=name, destination=r["destination"],
            start_at=util.parse_dt(r["start_at"]), holes=int(r.get("holes", 18)),
            players_listed=seats, price_cents=price, fees_cents=fees,
            price_basis="per player green fee (fees listed separately when known)",
            distance_miles=r.get("distance_miles"),
            walking_allowed=r.get("walking_allowed"), rating=r.get("rating"),
            booking_url=url, course_traits=tuple(r.get("course_traits", ())),
            notes=notes, source=self.source, observed_at=self.observed_at,
            data_status="fixture", flags=tuple(sorted(set(flags))),
        )

    def search(self, destination: str, date_from: date, date_to: date) -> list[TeeTime]:
        want = destination.strip().lower()
        return sorted(
            (t for t in self._rows
             if t.destination.lower() == want and date_from <= t.start_at.date() <= date_to),
            key=lambda t: (t.start_at, t.id),
        )

    def get(self, tee_time_id: str) -> TeeTime | None:
        return next((t for t in self._rows if t.id == tee_time_id), None)

    def find_course(self, name: str, day: date | None = None) -> TeeTime | None:
        """First fixture row whose course name contains ``name`` (optionally on a date)."""
        want = " ".join(name.lower().split())
        rows = [t for t in self._rows if want and want in t.course_name.lower()]
        on_day = [t for t in rows if day and t.start_at.date() == day]
        return (on_day or rows or [None])[0]

    def destinations(self) -> list[str]:
        return sorted({t.destination for t in self._rows})
