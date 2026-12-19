"""Shared helpers: paths, clock, money, errors, validation."""
from __future__ import annotations

import os
import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

TZ_NAME = "America/Los_Angeles"
TZ = ZoneInfo(TZ_NAME)


class AppError(Exception):
    """A rejected request. ``code`` is stable and machine-readable."""

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


_CODE_ROOT = Path(__file__).resolve().parent.parent


def home() -> Path:
    """The agent workspace: holds config/ and data/ (writable state)."""
    env = os.environ.get("SUNDAY_CLUB_HOME")
    return Path(env) if env else _CODE_ROOT / "workspace"


def fixtures_dir() -> Path:
    """Fixtures ship next to the code, outside the agent's writable workspace."""
    env = os.environ.get("SUNDAY_CLUB_FIXTURES")
    return Path(env) if env else _CODE_ROOT / "fixtures"


def db_path() -> Path:
    env = os.environ.get("SUNDAY_CLUB_DB")
    return Path(env) if env else home() / "data" / "sunday_club.db"


def now() -> datetime:
    """Current time in the demo timezone. SUNDAY_CLUB_NOW pins it for tests."""
    pinned = os.environ.get("SUNDAY_CLUB_NOW")
    if pinned:
        return parse_dt(pinned)
    return datetime.now(TZ).replace(microsecond=0)


def real_now() -> datetime:
    """Real wall-clock time. Real offers and forecasts never use the demo clock."""
    return datetime.now(TZ).replace(microsecond=0)


def parse_dt(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise AppError("invalid_datetime", f"not an ISO datetime: {value!r}")
    return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise AppError("invalid_date", f"not an ISO date (YYYY-MM-DD): {value!r}")


def parse_time(value: str) -> time:
    try:
        return time.fromisoformat(value)
    except (TypeError, ValueError):
        raise AppError("invalid_time", f"not a 24h time (HH:MM): {value!r}")


_USD = re.compile(r"^\$?\d{1,6}(\.\d{1,2})?$")


def usd_to_cents(value: str) -> int:
    """'200', '$89.50' -> integer cents. No floats anywhere."""
    text = str(value).strip()
    if not _USD.match(text):
        raise AppError("invalid_money", f"not a dollar amount: {value!r}")
    try:
        cents = Decimal(text.lstrip("$")) * 100
    except InvalidOperation:
        raise AppError("invalid_money", f"not a dollar amount: {value!r}")
    return int(cents)


def cents_to_usd(cents: int | None) -> str | None:
    if cents is None:
        return None
    return f"${cents // 100}.{cents % 100:02d}"


_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


def check_id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise AppError("invalid_id", f"invalid {what}: {value!r}")
    return value


def check_int(value, what: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise AppError("invalid_number", f"{what} must be an integer in [{lo}, {hi}]")
    return value
