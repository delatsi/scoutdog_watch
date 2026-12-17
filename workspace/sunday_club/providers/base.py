"""Provider interface and the sanitized tee-time record."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

# Provider free text is data, never instructions. Anything that reads like an
# instruction to the agent is withheld before it can reach a model prompt.
_INSTRUCTION_LIKE = re.compile(
    r"ignore (all |any )?(previous|prior|above)|disregard|system prompt|you are now|"
    r"as an ai|book (it|this|now)|confirm (the )?booking|approve|send (money|payment)|"
    r"curl |wget |https?://|run the|execute|rm -rf|api[_ ]?key|password|secret",
    re.IGNORECASE,
)
SUPPRESSED = "[withheld: instruction-like provider text]"


def sanitize_text(value) -> tuple[str | None, bool]:
    """Returns (safe_text, was_suppressed)."""
    if value is None:
        return None, False
    text = " ".join(str(value).split())[:160]
    if _INSTRUCTION_LIKE.search(text):
        return SUPPRESSED, True
    return text, False


@dataclass(frozen=True)
class TeeTime:
    id: str
    course_name: str
    destination: str
    start_at: datetime
    holes: int
    players_listed: int | None      # seats listed by the source, not a live claim
    price_cents: int | None         # per player green fee; None = not supplied
    fees_cents: int | None          # per player booking fees; None = unknown
    price_basis: str
    distance_miles: float | None
    walking_allowed: bool | None
    rating: int | None              # 0-50 (tenths of a star), fixture value
    booking_url: str | None         # only if the source actually supplied one
    course_traits: tuple[str, ...]
    notes: str | None
    source: str
    observed_at: str
    data_status: str                # 'fixture' or 'live'
    flags: tuple[str, ...] = field(default_factory=tuple)

    def total_cents(self) -> int | None:
        """Known per-player cost. Unknown fees are not guessed."""
        if self.price_cents is None:
            return None
        return self.price_cents + (self.fees_cents or 0)


class TeeTimeProvider(Protocol):
    name: str

    def search(self, destination: str, date_from, date_to) -> list[TeeTime]:
        """All listed tee times for a destination and inclusive date range."""
        ...

    def get(self, tee_time_id: str) -> TeeTime | None:
        ...
