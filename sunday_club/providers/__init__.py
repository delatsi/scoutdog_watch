"""Tee-time providers. Only the fixture provider ships in the MVP."""
from __future__ import annotations

from ..util import AppError
from .base import TeeTime, TeeTimeProvider
from .fixture import FixtureProvider


def get_provider(name: str = "fixture") -> TeeTimeProvider:
    if name == "fixture":
        return FixtureProvider()
    raise AppError(
        "provider_unavailable",
        f"provider {name!r} is not configured; only 'fixture' ships in this MVP "
        "(no live source is authorized).",
    )


__all__ = ["TeeTime", "TeeTimeProvider", "FixtureProvider", "get_provider"]
