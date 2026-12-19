"""Owner approval gate, tied to the exact round, price and confirmed group.

An approval stores a fingerprint of what the owner saw. Any change to the tee
time, the price or the confirmed foursome produces a different fingerprint, so
an old approval can never be replayed against a changed plan.
"""
from __future__ import annotations

import hashlib
import json

from . import db, util
from .util import AppError


def snapshot(conn, round_id: str) -> dict:
    r = conn.execute("SELECT * FROM rounds WHERE id = ?", (round_id,)).fetchone()
    if not r:
        raise AppError("round_not_found", f"no round {round_id!r}")
    group = [row["player_id"] for row in conn.execute(
        "SELECT player_id FROM rsvps WHERE round_id = ? AND status = 'confirmed'"
        " ORDER BY player_id", (round_id,))]
    per_player = r["price_cents"] + (r["fees_cents"] or 0)
    return {
        "round_id": r["id"],
        "tee_time_id": r["tee_time_id"],
        "course_name": r["course_name"],
        "start_at": r["start_at"],
        "price_cents": r["price_cents"],
        "fees_cents": r["fees_cents"],
        "price_basis": r["price_basis"],
        "per_player_cents": per_player,
        "confirmed_players": group,
        "group_total_known_cents": per_player * len(group),
    }


def fingerprint(snap: dict) -> str:
    canonical = json.dumps(snap, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def request(conn, actor: dict, round_id: str) -> dict:
    with db.tx(conn):
        snap = snapshot(conn, round_id)
        fp = fingerprint(snap)
        _invalidate(conn, round_id, "superseded by a new approval request", actor["id"])
        conn.execute(
            "INSERT INTO approvals (round_id, fingerprint, snapshot, status, requested_at)"
            " VALUES (?,?,?,'pending',?)",
            (round_id, fp, json.dumps(snap, sort_keys=True), util.now().isoformat()))
        db.audit(conn, actor["id"], "approval.request", f"round:{round_id}",
                 None, "pending", fingerprint=fp)
    from . import rsvp
    st = rsvp.status(conn, round_id)
    return {"round_id": round_id, "status": "pending", "fingerprint": fp, "approving": snap,
            "show_owner": {
                "course": snap["course_name"], "start_at": snap["start_at"],
                "players": [p["name"] for p in st["confirmed"]],
                "price": st["pricing"]["summary"],
            },
            "note": "Only the owner can approve, and only this exact plan. Pass the "
                    "fingerprint to `approval grant`; there is no need to show it."}


def decide(conn, actor: dict, round_id: str, fp: str, approve: bool = True) -> dict:
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can approve or reject a round")
    with db.tx(conn):
        row = conn.execute(
            "SELECT * FROM approvals WHERE round_id = ? AND status = 'pending'"
            " ORDER BY id DESC LIMIT 1", (round_id,)).fetchone()
        if not row:
            raise AppError("no_pending_approval",
                           "nothing is pending for this round; request approval again")
        current = fingerprint(snapshot(conn, round_id))
        if fp != row["fingerprint"] or current != row["fingerprint"]:
            conn.execute(
                "UPDATE approvals SET status='invalidated', invalidated_reason=? WHERE id=?",
                ("fingerprint mismatch at decision time", row["id"]))
            db.audit(conn, actor["id"], "approval.stale", f"round:{round_id}",
                     "pending", "invalidated", given=fp, pending=row["fingerprint"],
                     current=current)
            stale = True
        else:
            new = "approved" if approve else "rejected"
            conn.execute(
                "UPDATE approvals SET status=?, decided_by=?, decided_at=? WHERE id=?",
                (new, actor["id"], util.now().isoformat(), row["id"]))
            db.audit(conn, actor["id"], f"approval.{new}", f"round:{round_id}",
                     "pending", new, fingerprint=fp)
            stale = False
    if stale:
        raise AppError("stale_approval",
                       "the round changed since approval was requested; nothing was approved",
                       current_fingerprint=current)
    return status(conn, round_id)


def _invalidate(conn, round_id: str, reason: str, actor: str = "system") -> int:
    rows = conn.execute(
        "SELECT id, status FROM approvals WHERE round_id = ?"
        " AND status IN ('pending','approved')", (round_id,)).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE approvals SET status='invalidated', invalidated_reason=? WHERE id=?",
            (reason, row["id"]))
        db.audit(conn, actor, "approval.invalidated", f"round:{round_id}",
                 row["status"], "invalidated", reason=reason)
    return len(rows)


def invalidate_if_changed(conn, round_id: str, reason: str, actor: str = "system") -> int:
    """Call inside the transaction that changed the round."""
    current = fingerprint(snapshot(conn, round_id))
    stale = conn.execute(
        "SELECT COUNT(*) FROM approvals WHERE round_id = ?"
        " AND status IN ('pending','approved') AND fingerprint != ?",
        (round_id, current)).fetchone()[0]
    return _invalidate(conn, round_id, reason, actor) if stale else 0


def status(conn, round_id: str) -> dict:
    snap = snapshot(conn, round_id)
    current = fingerprint(snap)
    row = conn.execute(
        "SELECT * FROM approvals WHERE round_id = ? ORDER BY id DESC LIMIT 1",
        (round_id,)).fetchone()
    if not row:
        state, valid = "not_requested", False
    else:
        state = row["status"]
        # Defence in depth: even an 'approved' row only counts if it still matches.
        valid = state == "approved" and row["fingerprint"] == current
        if state == "approved" and not valid:
            state = "invalidated"
    return {
        "round_id": round_id,
        "status": state,
        "valid_for_handoff": valid,
        "current_fingerprint": current,
        "approved_fingerprint": row["fingerprint"] if row else None,
        "decided_by": row["decided_by"] if row else None,
        "invalidated_reason": row["invalidated_reason"] if row else None,
        "current": snap,
    }


def handoff(conn, actor: dict, round_id: str) -> dict:
    """Manual booking handoff. This MVP never books or pays for anything."""
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can receive the booking handoff")
    st = status(conn, round_id)
    if not st["valid_for_handoff"]:
        raise AppError("approval_required",
                       f"approval is {st['status']}; request and approve the current plan first",
                       approval=st)
    r = conn.execute("SELECT * FROM rounds WHERE id = ?", (round_id,)).fetchone()
    with db.tx(conn):
        db.audit(conn, actor["id"], "handoff.issued", f"round:{round_id}",
                 None, None, fingerprint=st["current_fingerprint"])
    snap = st["current"]
    return {
        "round_id": round_id,
        "booking_executed": False,
        "payment_executed": False,
        "notice": "NO BOOKING OR PAYMENT WAS MADE. The owner must book manually.",
        "data_status": r["data_status"],
        "availability": "NOT ASSERTED: confirm the tee time with the course before booking",
        "manual_steps": [
            f"Contact {snap['course_name']} and ask for {snap['start_at']} "
            f"for {len(snap['confirmed_players'])} players.",
            f"Expect {util.cents_to_usd(snap['per_player_cents'])} per player, "
            + ("all-in." if snap["price_basis"] == "all_in" else
               f"which is {util.cents_to_usd(snap['price_cents'])} green fee plus "
               f"{util.cents_to_usd(snap['fees_cents'])} fees." if snap["fees_cents"] is not None
               else "green fee only; fees are unknown, ask the course."),
            f"Group total for {len(snap['confirmed_players'])} players: "
            f"{util.cents_to_usd(snap['group_total_known_cents'])}.",
            "If the time or price differs, come back: the approval will not cover it.",
        ],
        "approved": snap,
    }
