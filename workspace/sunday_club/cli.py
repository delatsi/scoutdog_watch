"""`python3 -m sunday_club.cli` : the typed JSON tool the OpenClaw agent calls.

Every command prints exactly one JSON object. Success is {"ok": true, ...};
a rejected request is {"ok": false, "error": {...}} with exit status 2.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import approvals, brief, db, ranking, rsvp, style, train, trip, util
from .providers import get_provider
from .util import AppError


def load_config(name: str) -> dict:
    """config/<name>.json if the user made one, else the committed example."""
    for candidate in (f"{name}.json", f"{name}.example.json"):
        path = util.home() / "config" / candidate
        if path.exists():
            data = json.loads(path.read_text())
            data["_config_file"] = candidate
            return data
    raise AppError("config_missing", f"no config/{name}.json or example found")


def actor(conn, args) -> dict:
    channel = args.channel or os.environ.get("SUNDAY_CLUB_CHANNEL", "local")
    sender = args.sender or os.environ.get("SUNDAY_CLUB_SENDER", "owner")
    return rsvp.resolve_sender(conn, channel, sender)


def criteria(args, group_default: int = 1) -> ranking.Criteria:
    return ranking.Criteria(
        budget_cents=util.usd_to_cents(args.budget_usd) if getattr(args, "budget_usd", None) else None,
        earliest=util.parse_time(args.earliest) if args.earliest else None,
        latest=util.parse_time(args.latest) if args.latest else None,
        desired=util.parse_time(args.desired) if getattr(args, "desired", None) else None,
        max_distance_miles=args.max_distance,
        group_size=util.check_int(args.group_size or group_default, "group size", 1, 4),
        holes=args.holes,
        walking=args.walking,
    )


def date_range(args):
    d1, d2 = util.parse_date(args.date_from), util.parse_date(args.date_to)
    if d2 < d1:
        raise AppError("invalid_date_range", "--to is before --from")
    if (d2 - d1).days > 31:
        raise AppError("invalid_date_range", "date range is limited to 31 days")
    return d1, d2


def destination(args) -> str:
    dest = " ".join(args.destination.lower().split())
    if not dest or len(dest) > 60:
        raise AppError("invalid_destination", "destination is empty or too long")
    return dest


# ---- commands -------------------------------------------------------------

def cmd_reset(conn, args):
    with db.tx(conn):
        for table in ("audit_log", "approvals", "outbox", "invitations", "rsvps",
                      "rounds", "trips", "identities", "players"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
        seeded = 0
        if args.seed:
            raw = json.loads((util.home() / "fixtures" / "players.json").read_text())
            for p in raw["players"]:
                conn.execute(
                    "INSERT INTO players (id, display_name, is_owner, approved_recipient)"
                    " VALUES (?,?,?,?)",
                    (util.check_id(p["id"]), p["display_name"], int(p.get("is_owner", False)),
                     int(p.get("approved_recipient", False))))
                for channel, ext in p.get("identities", []):
                    conn.execute("INSERT INTO identities VALUES (?,?,?)", (channel, ext, p["id"]))
                seeded += 1
        db.audit(conn, "operator", "state.reset", "database", seeded_players=seeded)
    return {"reset": True, "seeded_players": seeded, "db": str(util.db_path()),
            "note": "All players are synthetic."}


def cmd_whoami(conn, args):
    a = actor(conn, args)
    return {"player": a["id"], "name": a["display_name"], "is_owner": bool(a["is_owner"])}


def cmd_play_search(conn, args):
    d1, d2 = date_range(args)
    provider = get_provider(args.provider)
    found = provider.search(destination(args), d1, d2)
    out = ranking.rank(found, criteria(args), limit=util.check_int(args.limit, "limit", 1, 10))
    out.update(
        provider=provider.name, data_status="fixture",
        label="FIXTURE DATA: synthetic tee times. Availability is not asserted.",
        query={"destination": destination(args), "from": d1.isoformat(), "to": d2.isoformat(),
               "budget_usd_per_player": args.budget_usd, "group_size": args.group_size or 1},
    )
    if not found:
        out["note"] = (f"no fixture rows for that destination/date range; fixture "
                       f"destinations: {provider.destinations()}")
    return out


def cmd_club_propose(conn, args):
    a = actor(conn, args)
    t = get_provider(args.provider).get(args.tee_time)
    if not t:
        raise AppError("tee_time_not_found", f"no tee time {args.tee_time!r}")
    return rsvp.propose(conn, a, t)


def cmd_club_invite(conn, args):
    players = [util.check_id(p.strip(), "player id") for p in args.players.split(",") if p.strip()]
    return rsvp.invite(conn, actor(conn, args), args.round, players, args.transport)


def cmd_club_rsvp(conn, args):
    return rsvp.respond(conn, actor(conn, args), args.round, args.answer)


def _round_id(conn, args) -> str:
    rid = args.round or rsvp.latest_round_id(conn)
    if not rid:
        raise AppError("no_round", "no round exists yet")
    return rid


def cmd_club_status(conn, args):
    return rsvp.status(conn, _round_id(conn, args))


def cmd_club_set_price(conn, args):
    return rsvp.update_price(conn, actor(conn, args), args.round, util.usd_to_cents(args.price_usd))


def cmd_club_outbox(conn, args):
    rows = [dict(r) for r in conn.execute("SELECT * FROM outbox ORDER BY id")]
    return {"label": "SIMULATED OUTBOX: none of these were delivered", "messages": rows}


def cmd_approval_request(conn, args):
    a = actor(conn, args)
    if not a["is_owner"]:
        raise AppError("not_owner", "only the owner can request approval")
    return approvals.request(conn, a, args.round)


def cmd_approval_grant(conn, args):
    return approvals.decide(conn, actor(conn, args), args.round, args.fingerprint, True)


def cmd_approval_reject(conn, args):
    return approvals.decide(conn, actor(conn, args), args.round, args.fingerprint, False)


def cmd_approval_status(conn, args):
    return approvals.status(conn, _round_id(conn, args))


def cmd_handoff(conn, args):
    return approvals.handoff(conn, actor(conn, args), args.round)


def cmd_away_plan(conn, args):
    d1, d2 = date_range(args)
    provider = get_provider(args.provider)
    found = provider.search(destination(args), d1, d2)
    plan = trip.plan(
        found, rounds=args.rounds,
        total_budget_cents=util.usd_to_cents(args.total_budget_usd),
        criteria=criteria(args), blackouts=[trip.parse_blackout(b) for b in args.blackout],
        buffer_min=args.buffer_min)
    plan.update(provider=provider.name, data_status="fixture",
                label="FIXTURE DATA: an unconfirmed plan, not a booking.",
                destination=destination(args), dates=[d1.isoformat(), d2.isoformat()])
    if args.save:
        with db.tx(conn):
            n = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0] + 1
            trip_id = f"t{n}"
            conn.execute("INSERT INTO trips VALUES (?,?,?,?)",
                         (trip_id, util.now().isoformat(),
                          json.dumps(plan["request"]), json.dumps(plan)))
            db.audit(conn, "owner", "trip.saved", f"trip:{trip_id}", feasible=plan["feasible"])
        plan["trip_id"] = trip_id
    return plan


def cmd_away_propose(conn, args):
    """Turn a saved itinerary into CLUB rounds so the group can be invited."""
    a = actor(conn, args)
    row = conn.execute("SELECT * FROM trips WHERE id = ?", (args.trip,)).fetchone()
    if not row:
        raise AppError("trip_not_found", f"no saved trip {args.trip!r}")
    plan = json.loads(row["plan"])
    if not plan["feasible"]:
        raise AppError("trip_infeasible", "this trip has no feasible itinerary to propose")
    provider = get_provider()
    rounds = []
    for item in plan["itinerary"]["rounds"]:
        rounds.append(rsvp.propose(conn, a, provider.get(item["tee_time_id"]), trip_id=args.trip))
    return {"trip_id": args.trip, "rounds": rounds,
            "next": "invite players to each round with `club invite`"}


def cmd_train_plan(conn, args):
    traits = []
    rid = args.round or rsvp.latest_round_id(conn)
    course = None
    if rid:
        r = conn.execute("SELECT * FROM rounds WHERE id = ?", (rid,)).fetchone()
        if not r:
            raise AppError("round_not_found", f"no round {rid!r}")
        tee = get_provider().get(r["tee_time_id"])
        traits, course = (list(tee.course_traits) if tee else []), r["course_name"]
    focus = [f.strip() for f in args.focus.split(",") if f.strip()] if args.focus else None
    profile = load_config("golf-profile")
    out = train.plan(profile, args.minutes, focus, traits)
    out.update(for_course=course, course_traits=traits, profile_file=profile["_config_file"])
    return out


def cmd_style_outfit(conn, args):
    if args.destination and args.date:
        dest, day = destination(args), util.parse_date(args.date)
    else:
        r = conn.execute("SELECT * FROM rounds WHERE id = ?", (_round_id(conn, args),)).fetchone()
        if not r:
            raise AppError("round_not_found", f"no round {args.round!r}")
        dest, day = r["destination"], util.parse_dt(r["start_at"]).date()
    wardrobe = load_config("wardrobe")
    out = style.outfit(wardrobe["items"], style.weather_for(dest, day))
    out.update(destination=dest, date=day.isoformat(), wardrobe_file=wardrobe["_config_file"])
    return out


def cmd_brief(conn, args):
    return brief.build(conn, load_config("golf-profile"), load_config("wardrobe")["items"],
                       args.round)


def cmd_audit(conn, args):
    return {"entries": db.audit_rows(conn, util.check_int(args.limit, "limit", 1, 500)),
            "note": "sender ids and message bodies are redacted"}


# ---- parser ---------------------------------------------------------------

class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise AppError("usage", message, usage=self.format_usage().strip())


def build_parser() -> Parser:
    p = Parser(prog="sunday_club", description="The Sunday Club golf concierge tool")
    p.add_argument("--channel", help="messaging channel of the sender (from transport metadata)")
    p.add_argument("--sender", help="sender id on that channel (from transport metadata)")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)

    def search_args(s, budget=True):
        s.add_argument("--destination", required=True)
        s.add_argument("--from", dest="date_from", required=True)
        s.add_argument("--to", dest="date_to", required=True)
        if budget:
            s.add_argument("--budget-usd", help="per player, per round")
            s.add_argument("--desired", help="ideal tee time HH:MM")
        s.add_argument("--earliest", help="HH:MM")
        s.add_argument("--latest", help="HH:MM")
        s.add_argument("--max-distance", type=float)
        s.add_argument("--group-size", type=int)
        s.add_argument("--holes", type=int, choices=(9, 18))
        s.add_argument("--walking", action="store_true")
        s.add_argument("--provider", default="fixture")

    s = sub.add_parser("reset"); s.add_argument("--seed", action="store_true"); s.set_defaults(fn=cmd_reset)
    s = sub.add_parser("whoami"); s.set_defaults(fn=cmd_whoami)

    play = sub.add_parser("play").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = play.add_parser("search"); search_args(s)
    s.add_argument("--limit", type=int, default=5); s.set_defaults(fn=cmd_play_search)

    club = sub.add_parser("club").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = club.add_parser("propose"); s.add_argument("--tee-time", required=True)
    s.add_argument("--provider", default="fixture"); s.set_defaults(fn=cmd_club_propose)
    s = club.add_parser("invite"); s.add_argument("--round", required=True)
    s.add_argument("--players", required=True, help="comma-separated player ids")
    s.add_argument("--transport", default="simulated"); s.set_defaults(fn=cmd_club_invite)
    s = club.add_parser("rsvp"); s.add_argument("--round", required=True)
    s.add_argument("--answer", required=True); s.set_defaults(fn=cmd_club_rsvp)
    s = club.add_parser("status"); s.add_argument("--round"); s.set_defaults(fn=cmd_club_status)
    s = club.add_parser("set-price"); s.add_argument("--round", required=True)
    s.add_argument("--price-usd", required=True); s.set_defaults(fn=cmd_club_set_price)
    s = club.add_parser("outbox"); s.set_defaults(fn=cmd_club_outbox)

    appr = sub.add_parser("approval").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = appr.add_parser("request"); s.add_argument("--round", required=True)
    s.set_defaults(fn=cmd_approval_request)
    for name, fn in (("grant", cmd_approval_grant), ("reject", cmd_approval_reject)):
        s = appr.add_parser(name); s.add_argument("--round", required=True)
        s.add_argument("--fingerprint", required=True); s.set_defaults(fn=fn)
    s = appr.add_parser("status"); s.add_argument("--round"); s.set_defaults(fn=cmd_approval_status)

    s = sub.add_parser("handoff"); s.add_argument("--round", required=True); s.set_defaults(fn=cmd_handoff)

    away = sub.add_parser("away").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = away.add_parser("plan"); search_args(s, budget=False)
    s.add_argument("--rounds", type=int, required=True)
    s.add_argument("--total-budget-usd", required=True, help="per golfer, whole trip")
    s.add_argument("--blackout", action="append", default=[], help="START/END ISO datetimes")
    s.add_argument("--buffer-min", type=int, default=45)
    s.add_argument("--save", action="store_true"); s.set_defaults(fn=cmd_away_plan)
    s = away.add_parser("propose"); s.add_argument("--trip", required=True)
    s.set_defaults(fn=cmd_away_propose)

    tr = sub.add_parser("train").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = tr.add_parser("plan"); s.add_argument("--minutes", type=int, default=40)
    s.add_argument("--focus"); s.add_argument("--round"); s.set_defaults(fn=cmd_train_plan)

    st = sub.add_parser("style").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = st.add_parser("outfit"); s.add_argument("--round"); s.add_argument("--destination")
    s.add_argument("--date"); s.set_defaults(fn=cmd_style_outfit)

    s = sub.add_parser("brief"); s.add_argument("--round"); s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("audit"); s.add_argument("--limit", type=int, default=50)
    s.set_defaults(fn=cmd_audit)
    return p


def run(argv: list[str]) -> tuple[int, dict]:
    try:
        args = build_parser().parse_args(argv)
        conn = db.connect()
        try:
            result = args.fn(conn, args)
        finally:
            conn.close()
        return 0, {"ok": True, **result}
    except AppError as e:
        return 2, {"ok": False, "error": {"code": e.code, "message": e.message, **e.details}}


def main(argv=None) -> int:
    code, payload = run(sys.argv[1:] if argv is None else argv)
    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
