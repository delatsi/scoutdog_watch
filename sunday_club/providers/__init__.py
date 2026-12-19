"""Tee-time providers: the synthetic fixture, and offers the user supplied."""
from __future__ import annotations

from ..util import AppError
from .base import TeeTime, TeeTimeProvider
from .fixture import FixtureProvider
from .supplied import SuppliedProvider


def get_provider(name: str = "fixture", conn=None) -> TeeTimeProvider:
    if name == "fixture":
        return FixtureProvider()
    if name == "supplied" and conn is not None:
        return SuppliedProvider(conn)
    raise AppError(
        "provider_unavailable",
        f"provider {name!r} is not configured. Available: 'fixture' (synthetic) and "
        "'supplied' (offers the user saw on a real booking page). No tee-time source "
        "is queried automatically: none is authorized for automated access.",
    )


def provider_for(tee_time_id: str, conn) -> TeeTimeProvider:
    """Supplied offers have ids starting 'us-'; everything else is fixture."""
    return get_provider("supplied" if str(tee_time_id).startswith("us-") else "fixture", conn)


__all__ = ["TeeTime", "TeeTimeProvider", "FixtureProvider", "SuppliedProvider",
           "get_provider", "provider_for"]
