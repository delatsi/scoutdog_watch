"""CLUB: round proposals, invitations and transactional RSVPs."""
from __future__ import annotations

import json

from . import approvals, db, util
from .providers.base import TeeTime
from .util import AppError

CAPACITY = 4
IN_WORDS = {"in", "yes", "y", "accept", "confirm"}
OUT_WORDS = {"out", "no", "n", "decline", "cancel"}


def resolve_sender(conn, channel: str, sender_id: str) -> dict:
    """Map a transport-authenticated sender to a known player.

    The (channel, sender_id) pair must come from the messaging transport's own
    metadata, never from message text. Unknown senders are rejected.
    """
    row = conn.execute(
        "SELECT p.* FROM identities i JOIN players p ON p.id = i.player_id"
        " WHERE i.channel = ? AND i.external_id = ?", (channel, str(sender_id))).fetchone()
    if not row:
        with db.tx(conn):
            db.audit(conn, "unknown", "auth.rejected", f"channel:{channel}",
                     sender_id=sender_id)
        raise AppError("unknown_sender", "sender is not a known member of this group")
    return dict(row)


def owner(conn) -> dict:
    row = conn.execute("SELECT * FROM players WHERE is_owner = 1").fetchone()
    if not row:
        raise AppError("no_owner", "no owner is configured; run `reset --seed`")
    return dict(row)


def _round(conn, round_id: str):
    r = conn.execute("SELECT * FROM rounds WHERE id = ?", (round_id,)).fetchone()
    if not r:
        raise AppError("round_not_found", f"no round {round_id!r}")
    return r


def _next_seq(conn, round_id: str) -> int:
    return conn.execute("SELECT COALESCE(MAX(seq), -1) + 1 FROM rsvps WHERE round_id = ?",
                        (round_id,)).fetchone()[0]


def propose(conn, actor: dict, t: TeeTime, trip_id: str | None = None) -> dict:
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can propose a round")
    if t.price_cents is None:
        raise AppError("missing_price", "cannot propose a round without a listed price")
    now = util.now().isoformat()
    with db.tx(conn):
        # Idempotent: proposing the same tee time again returns the open round
        # instead of creating a second one (a retried turn must not duplicate).
        dup = conn.execute(
            "SELECT id FROM rounds WHERE tee_time_id = ? AND host_id = ? AND status = 'proposed'"
            " ORDER BY rowid LIMIT 1", (t.id, actor["id"])).fetchone()
        if dup:
            out = status(conn, dup["id"])
            out["already_proposed"] = True
            return out
        n = conn.execute("SELECT COUNT(*) FROM rounds").fetchone()[0] + 1
        round_id = f"r{n}"
        conn.execute(
            "INSERT INTO rounds (id, host_id, tee_time_id, course_name, destination, start_at,"
            " price_cents, fees_cents, capacity, data_status, source, observed_at, trip_id,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (round_id, actor["id"], t.id, t.course_name, t.destination, t.start_at.isoformat(),
             t.price_cents, t.fees_cents, CAPACITY, t.data_status, t.source, t.observed_at,
             trip_id, now))
        # The host takes one of the four seats.
        conn.execute(
            "INSERT INTO rsvps (round_id, player_id, status, role, seq, updated_at)"
            " VALUES (?,?,'confirmed','host',0,?)", (round_id, actor["id"], now))
        db.audit(conn, actor["id"], "round.proposed", f"round:{round_id}", None, "proposed",
                 tee_time_id=t.id, price_cents=t.price_cents)
        db.audit(conn, actor["id"], "rsvp.host_seated", f"round:{round_id}", None, "confirmed",
                 player=actor["id"])
    out = status(conn, round_id)
    out["already_proposed"] = False
    return out


def invite(conn, actor: dict, round_id: str, player_ids: list[str],
           transport: str = "simulated") -> dict:
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can send invitations")
    if transport not in ("simulated", "agent_channel"):
        raise AppError("invalid_transport", "transport must be 'simulated' or 'agent_channel'")
    if transport == "simulated" and db.setting(conn, "require_channel_context") == "1" \
            and not demo_crew(conn):
        raise AppError("simulated_transport_disabled",
                       "a real channel is configured; use --transport agent_channel")
    r = _round(conn, round_id)
    sent, skipped = [], []
    with db.tx(conn):
        for pid in dict.fromkeys(player_ids):
            p = conn.execute("SELECT * FROM players WHERE id = ?", (pid,)).fetchone()
            if not p or not p["approved_recipient"]:
                skipped.append({"player": pid, "reason": "not an approved test recipient"})
                db.audit(conn, actor["id"], "invite.refused", f"round:{round_id}", player=pid)
                continue
            if pid == r["host_id"]:
                skipped.append({"player": pid, "reason": "host is already seated"})
                continue
            if conn.execute("SELECT 1 FROM invitations WHERE round_id=? AND player_id=?",
                            (round_id, pid)).fetchone():
                skipped.append({"player": pid, "reason": "already invited"})
                continue
            body = (f"{p['display_name']}, you're invited: {r['course_name']} on "
                    f"{r['start_at']} ({util.TZ_NAME}), "
                    f"{util.cents_to_usd(r['price_cents'] + (r['fees_cents'] or 0))} per player"
                    f"{'' if r['fees_cents'] is not None else ' (fees unknown)'}. "
                    f"Reply IN or OUT.")
            if transport == "simulated":
                body = "[SIMULATED MESSAGE: not delivered to anyone] " + body
                conn.execute(
                    "INSERT INTO outbox (transport, to_player, body, created_at) VALUES (?,?,?,?)",
                    (transport, pid, body, util.now().isoformat()))
            conn.execute(
                "INSERT INTO invitations (round_id, player_id, transport, sent_at)"
                " VALUES (?,?,?,?)", (round_id, pid, transport, util.now().isoformat()))
            db.audit(conn, actor["id"], "invite.recorded", f"round:{round_id}", None,
                     transport, player=pid)
            sent.append({"player": pid, "transport": transport, "message": body})
    return {
        "round_id": round_id, "transport": transport, "invited": sent, "skipped": skipped,
        "delivery": ("SIMULATED: messages were written to the local outbox only"
                     if transport == "simulated" else
                     "PENDING: the agent must deliver these via its messaging channel"),
    }


def demo_crew(conn) -> bool:
    """Operator switch (`reset --demo-crew`): the host may have the synthetic
    guests reply while a real chat channel is bound."""
    return db.setting(conn, "demo_crew") == "1"


def simulate(conn, actor: dict, round_id: str, steps: list[tuple[str, str]]) -> dict:
    """Record replies for synthetic guests, in order, through the normal RSVP path.

    Host only. On a bound chat channel it needs the operator's demo-crew switch,
    and it never stands in for a player who has a real account on that channel.
    Everything is checked before anything is written.
    """
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can simulate guest replies")
    bound = db.setting(conn, "require_channel_context") == "1"
    if bound and not demo_crew(conn):
        raise AppError("demo_crew_off",
                       "a real chat channel is configured and the demo crew is off; "
                       "guests reply for themselves (operator: reset with --demo-crew)")
    if not steps:
        raise AppError("invalid_replies", "give replies as player:in or player:out, comma-separated")
    r = _round(conn, round_id)
    channel = db.setting(conn, "trusted_channel", "telegram")
    players = {}
    for pid, answer in steps:
        if answer not in IN_WORDS | OUT_WORDS:
            raise AppError("invalid_replies", f"{pid}: answer must be in or out")
        p = conn.execute("SELECT * FROM players WHERE id = ?", (pid,)).fetchone()
        if not p:
            raise AppError("unknown_player", f"no player {pid!r}")
        if pid == r["host_id"] or p["is_owner"]:
            raise AppError("cannot_simulate_host", "the host answers for themselves")
        if bound and conn.execute("SELECT 1 FROM identities WHERE channel = ? AND player_id = ?",
                                  (channel, pid)).fetchone():
            raise AppError("player_has_real_account",
                           f"{pid} has a real chat account and must reply themselves")
        if not conn.execute("SELECT 1 FROM invitations WHERE round_id=? AND player_id=?",
                            (round_id, pid)).fetchone():
            raise AppError("not_invited", f"{pid} was not invited to this round")
        players[pid] = dict(p)
    done = []
    for pid, answer in steps:
        res = respond(conn, players[pid], round_id, answer)["result"]
        with db.tx(conn):
            db.audit(conn, actor["id"], "rsvp.simulated", f"round:{round_id}", None,
                     res["status"], player=pid, answer=answer)
        done.append({"player": pid, "name": players[pid]["display_name"], "answer": answer,
                     "status": res["status"], "duplicate": res["duplicate"],
                     "promoted": res.get("promoted"), "simulated": True})
    out = status(conn, round_id)
    out["steps"] = done
    out["label"] = ("SIMULATED REPLIES: no real person sent these. Seats, waitlist and "
                    "promotion were decided by the same rules as real replies.")
    return out


def respond(conn, player: dict, round_id: str, answer: str) -> dict:
    """IN/OUT from an authenticated player. Idempotent and atomic."""
    word = answer.strip().lower()
    if word in IN_WORDS:
        return _rsvp_in(conn, player, round_id)
    if word in OUT_WORDS:
        return _rsvp_out(conn, player, round_id)
    raise AppError("invalid_answer", "answer must be IN or OUT")


def _rsvp_in(conn, player: dict, round_id: str) -> dict:
    now = util.now().isoformat()
    with db.tx(conn):
        r = _round(conn, round_id)
        pid = player["id"]
        invited = pid == r["host_id"] or conn.execute(
            "SELECT 1 FROM invitations WHERE round_id=? AND player_id=?",
            (round_id, pid)).fetchone()
        if not invited:
            raise AppError("not_invited", "this player was not invited to this round")
        existing = conn.execute("SELECT * FROM rsvps WHERE round_id=? AND player_id=?",
                                (round_id, pid)).fetchone()
        if existing and existing["status"] in ("confirmed", "waitlisted"):
            # Duplicate RSVP: no seat consumed, no state change.
            result, duplicate, before = existing["status"], True, existing["status"]
        else:
            taken = conn.execute(
                "SELECT COUNT(*) FROM rsvps WHERE round_id=? AND status='confirmed'",
                (round_id,)).fetchone()[0]
            result = "confirmed" if taken < r["capacity"] else "waitlisted"
            seq = _next_seq(conn, round_id)
            before = existing["status"] if existing else None
            if existing:
                conn.execute(
                    "UPDATE rsvps SET status=?, seq=?, updated_at=? WHERE round_id=? AND player_id=?",
                    (result, seq, now, round_id, pid))
            else:
                conn.execute(
                    "INSERT INTO rsvps (round_id, player_id, status, role, seq, updated_at)"
                    " VALUES (?,?,?,'guest',?,?)", (round_id, pid, result, seq, now))
            db.audit(conn, pid, "rsvp.in", f"round:{round_id}", before, result, player=pid)
            if result == "confirmed":
                approvals.invalidate_if_changed(conn, round_id, "confirmed group changed", pid)
            duplicate = False
    out = status(conn, round_id)
    out["result"] = {"player": pid, "status": result, "duplicate": duplicate}
    return out


def _rsvp_out(conn, player: dict, round_id: str) -> dict:
    now = util.now().isoformat()
    promoted = None
    with db.tx(conn):
        r = _round(conn, round_id)
        pid = player["id"]
        if pid == r["host_id"]:
            raise AppError("host_cannot_leave", "the host cannot drop out; cancel the round instead")
        existing = conn.execute("SELECT * FROM rsvps WHERE round_id=? AND player_id=?",
                                (round_id, pid)).fetchone()
        if not existing:
            if not conn.execute("SELECT 1 FROM invitations WHERE round_id=? AND player_id=?",
                                (round_id, pid)).fetchone():
                raise AppError("not_invited", "this player was not invited to this round")
            conn.execute(
                "INSERT INTO rsvps (round_id, player_id, status, role, seq, updated_at)"
                " VALUES (?,?,'declined','guest',?,?)", (round_id, pid, _next_seq(conn, round_id), now))
            db.audit(conn, pid, "rsvp.out", f"round:{round_id}", None, "declined", player=pid)
            result, duplicate = "declined", False
        elif existing["status"] in ("declined", "cancelled"):
            result, duplicate = existing["status"], True
        else:
            was = existing["status"]
            conn.execute(
                "UPDATE rsvps SET status='cancelled', updated_at=? WHERE round_id=? AND player_id=?",
                (now, round_id, pid))
            db.audit(conn, pid, "rsvp.out", f"round:{round_id}", was, "cancelled", player=pid)
            result, duplicate = "cancelled", False
            if was == "confirmed":
                nxt = conn.execute(
                    "SELECT player_id FROM rsvps WHERE round_id=? AND status='waitlisted'"
                    " ORDER BY seq LIMIT 1", (round_id,)).fetchone()
                if nxt:
                    promoted = nxt["player_id"]
                    conn.execute(
                        "UPDATE rsvps SET status='confirmed', updated_at=?"
                        " WHERE round_id=? AND player_id=?", (now, round_id, promoted))
                    db.audit(conn, "system", "rsvp.promoted", f"round:{round_id}",
                             "waitlisted", "confirmed", player=promoted, vacated_by=pid)
                approvals.invalidate_if_changed(conn, round_id, "confirmed group changed", pid)
    out = status(conn, round_id)
    out["result"] = {"player": pid, "status": result, "duplicate": duplicate,
                     "promoted": promoted}
    return out


def update_price(conn, actor: dict, round_id: str, price_cents: int, basis: str) -> dict:
    """Record a changed price. Any existing approval stops being valid.

    ``basis`` is mandatory so fees are never added silently:
    'all_in' means the quote already includes fees; 'green_fee' means the
    listed fees (if any) are charged on top.
    """
    if not actor["is_owner"]:
        raise AppError("not_owner", "only the owner can change a round")
    if basis not in ("all_in", "green_fee"):
        raise AppError("price_basis_required",
                       "say whether the quoted price is all-in (fees included) or the green "
                       "fee before fees: --basis all_in | green_fee")
    util.check_int(price_cents, "price_cents", 0, 10_000_000)
    with db.tx(conn):
        r = _round(conn, round_id)
        before = r["price_cents"] + (r["fees_cents"] or 0)
        if basis == "all_in":
            conn.execute("UPDATE rounds SET price_cents=?, fees_cents=0, price_basis='all_in'"
                         " WHERE id=?", (price_cents, round_id))
            after = price_cents
        else:
            conn.execute("UPDATE rounds SET price_cents=?, price_basis='green_fee_plus_fees'"
                         " WHERE id=?", (price_cents, round_id))
            after = price_cents + (r["fees_cents"] or 0)
        db.audit(conn, actor["id"], "round.price_changed", f"round:{round_id}",
                 str(before), str(after), basis=basis)
        n = approvals.invalidate_if_changed(conn, round_id, "price changed", actor["id"])
    out = status(conn, round_id)
    out["approvals_invalidated"] = n
    return out


def status(conn, round_id: str) -> dict:
    r = _round(conn, round_id)
    rows = conn.execute(
        "SELECT v.*, p.display_name FROM rsvps v JOIN players p ON p.id = v.player_id"
        " WHERE v.round_id = ? ORDER BY v.seq", (round_id,)).fetchall()
    pick = lambda s: [{"player": x["player_id"], "name": x["display_name"], "role": x["role"]}
                      for x in rows if x["status"] == s]
    confirmed = pick("confirmed")
    answered = {x["player_id"] for x in rows}
    pending = [i["player_id"] for i in conn.execute(
        "SELECT player_id FROM invitations WHERE round_id=? ORDER BY sent_at, player_id",
        (round_id,)) if i["player_id"] not in answered]
    per_player = r["price_cents"] + (r["fees_cents"] or 0)
    usd = util.cents_to_usd
    if r["price_basis"] == "all_in":
        breakdown = "all-in quote, fees included"
    elif r["fees_cents"] is None:
        breakdown = f"{usd(r['price_cents'])} green fee; fees UNKNOWN and not included"
    else:
        breakdown = f"{usd(r['price_cents'])} green fee + {usd(r['fees_cents'])} fees"
    n = len(confirmed)
    pricing = {
        "basis": r["price_basis"],
        "per_player_display": usd(per_player),
        "breakdown": breakdown,
        "fees_included": r["price_basis"] == "all_in" or r["fees_cents"] is not None,
        "confirmed_players": n,
        "total_for_confirmed_display": usd(per_player * n),
        "total_if_all_four_play_display": usd(per_player * r["capacity"]),
        "summary": (f"{usd(per_player)} per player ({breakdown}). {n} confirmed so far: "
                    f"{usd(per_player * n)}. A full foursome would be "
                    f"{usd(per_player * r['capacity'])}."),
    }
    return {
        "round": {
            "round_id": r["id"], "course_name": r["course_name"],
            "destination": r["destination"], "start_at": r["start_at"],
            "timezone": util.TZ_NAME, "tee_time_id": r["tee_time_id"],
            "price_cents": r["price_cents"], "fees_cents": r["fees_cents"],
            "per_player_known_display": util.cents_to_usd(per_player),
            "capacity": r["capacity"], "data_status": r["data_status"],
            "source": r["source"], "observed_at": r["observed_at"],
            "booking_status": "NOT BOOKED: plan only, unconfirmed with the course",
        },
        "confirmed": confirmed,
        "waitlist": pick("waitlisted"),
        "declined": pick("declined"),
        "cancelled": pick("cancelled"),
        "no_reply": pending,
        "seats_open": r["capacity"] - len(confirmed),
        "simulated_replies_from": sorted({json.loads(a["detail"]).get("player") for a in conn.execute(
            "SELECT detail FROM audit_log WHERE action = 'rsvp.simulated' AND entity = ?",
            (f"round:{round_id}",))}),
        "invitation_transports": sorted({i["transport"] for i in conn.execute(
            "SELECT DISTINCT transport FROM invitations WHERE round_id=?", (round_id,))}),
        "pricing": pricing,
        "group_total_known_cents": per_player * len(confirmed),
        "group_total_known_display": util.cents_to_usd(per_player * len(confirmed)),
        "approval": approvals.status(conn, round_id)["status"],
    }


def current_round_id(conn) -> str | None:
    """The round every skill talks about by default: the next one still to be
    played, or failing that the most recently proposed."""
    row = conn.execute(
        "SELECT id FROM rounds WHERE status = 'proposed' AND start_at >= ?"
        " ORDER BY start_at, rowid LIMIT 1", (util.now().isoformat(),)).fetchone()
    if not row:
        row = conn.execute(
            "SELECT id FROM rounds ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
    return row["id"] if row else None


latest_round_id = current_round_id
