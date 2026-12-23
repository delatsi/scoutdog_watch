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
from . import live
from .providers import get_provider, provider_for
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


def trusted_sender() -> str | None:
    """Sender id that OpenClaw itself attached to this tool process.

    For a message that arrived on a chat channel, OpenClaw sets
    OPENCLAW_CHANNEL_CONTEXT={"sender":{"id":...},"chat":{"id":...}} in the exec
    environment. It comes from the channel's own metadata, not from message
    text and not from the command line the model wrote.
    """
    raw = os.environ.get("OPENCLAW_CHANNEL_CONTEXT")
    if not raw:
        return None
    try:
        sender = (json.loads(raw).get("sender") or {}).get("id")
    except (ValueError, AttributeError):
        raise AppError("bad_channel_context", "channel context is present but unreadable")
    return str(sender) if sender else None


def actor(conn, args) -> dict:
    """Who is acting. Channel metadata wins; text-supplied identity is refused."""
    bound = trusted_sender()
    if bound is not None:
        if args.channel or args.sender:
            with db.tx(conn):
                db.audit(conn, "channel-sender", "auth.impersonation_refused", "identity",
                         claimed_channel=args.channel, sender_id=args.sender)
            raise AppError("identity_bound",
                           "this message's sender is fixed by the chat channel; "
                           "--channel/--sender cannot be used to act as someone else")
        return rsvp.resolve_sender(conn, db.setting(conn, "trusted_channel", "telegram"), bound)
    if db.setting(conn, "require_channel_context") == "1" \
            and os.environ.get("SUNDAY_CLUB_OPERATOR") != "1":
        with db.tx(conn):
            db.audit(conn, "unknown", "auth.no_trusted_sender", "identity")
        raise AppError("no_trusted_sender",
                       "a chat channel is configured, and this request carries no "
                       "channel sender identity; nobody can be acted for")
    channel = args.channel or os.environ.get("SUNDAY_CLUB_CHANNEL", "local")
    sender = args.sender or os.environ.get("SUNDAY_CLUB_SENDER", "owner")
    return rsvp.resolve_sender(conn, channel, sender)


def guest_gate(conn, args) -> None:
    """Chat senders who are not the host may only RSVP and see the round."""
    if trusted_sender() is None or args.fn in GUEST_COMMANDS:
        return
    a = actor(conn, args)  # unknown senders and forged identity flags are refused here
    if not a["is_owner"]:
        with db.tx(conn):
            db.audit(conn, a["id"], "auth.guest_refused", "permission",
                     command=args.fn.__name__.removeprefix("cmd_"))
        raise AppError("guest_rsvp_only",
                       "guests can reply to an invitation (in, out, cancel) and see the "
                       "round; everything else is for the host")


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
    if trusted_sender() is not None or (db.setting(conn, "require_channel_context") == "1"
                                        and os.environ.get("SUNDAY_CLUB_OPERATOR") != "1"):
        raise AppError("operator_only", "reset is an operator command, not a chat command")
    db.recreate(conn)
    with db.tx(conn):
        seeded, bound = 0, 0
        if args.seed:
            if args.demo_now:
                util.parse_dt(args.demo_now)
                conn.execute("INSERT INTO settings VALUES ('demo_now', ?)", (args.demo_now,))
            raw = json.loads((util.fixtures_dir() / "players.json").read_text())
            for p in raw["players"]:
                conn.execute(
                    "INSERT INTO players (id, display_name, is_owner, approved_recipient)"
                    " VALUES (?,?,?,?)",
                    (util.check_id(p["id"]), p["display_name"], int(p.get("is_owner", False)),
                     int(p.get("approved_recipient", False))))
                for channel, ext in p.get("identities", []):
                    conn.execute("INSERT INTO identities VALUES (?,?,?)", (channel, ext, p["id"]))
                seeded += 1
            # Operator file (kept outside the agent workspace) mapping real chat
            # accounts to the synthetic players. Supplying it switches the tool
            # to channel-bound identity.
            if args.identities:
                from pathlib import Path
                cfg = json.loads(Path(args.identities).read_text())
                channel = cfg.get("channel", "telegram")
                for ext, pid in cfg.get("identities", {}).items():
                    conn.execute("INSERT INTO identities VALUES (?,?,?)",
                                 (channel, str(ext), util.check_id(pid)))
                    bound += 1
                conn.execute("INSERT INTO settings VALUES ('trusted_channel', ?)", (channel,))
                conn.execute("INSERT INTO settings VALUES ('require_channel_context', '1')")
            if args.demo_crew:
                conn.execute("INSERT INTO settings VALUES ('demo_crew', '1')")
        db.audit(conn, "operator", "state.reset", "database", seeded_players=seeded,
                 channel_identities=bound, demo_crew=bool(args.seed and args.demo_crew))
    return {"reset": True, "seeded_players": seeded, "channel_identities_bound": bound,
            "demo_crew": bool(args.seed and args.demo_crew),
            "identity_mode": "channel-bound" if bound else "local (simulated guests allowed)",
            "note": "All players are synthetic names."}


def cmd_whoami(conn, args):
    a = actor(conn, args)
    return {"player": a["id"], "name": a["display_name"], "is_owner": bool(a["is_owner"]),
            "identity_source": "chat channel metadata" if trusted_sender() else "local operator"}


SUPPLIED_LABEL = ("REAL OFFERS SUPPLIED BY THE USER: each was seen on the named source at its "
                  "observed_at time and has not been re-checked. Availability and pricing may "
                  "change before booking. Booking is manual, on the source page.")


def _clock(provider):
    """Fixture rows live on the demo clock; real offers on the real one."""
    return util.real_now() if provider.name == "supplied" else util.now()


def _provenance(provider) -> dict:
    if provider.name == "supplied":
        return {"data_status": "user-supplied", "label": SUPPLIED_LABEL}
    return {"data_status": "fixture",
            "label": "FIXTURE DATA: synthetic tee times. Availability is not asserted."}


def _home_point(prefs: dict):
    hp = prefs.get("home_point") or {}
    if not isinstance(hp.get("lat"), (int, float)) or not isinstance(hp.get("lon"), (int, float)):
        raise AppError("home_point_missing", "preferences need home_point {lat, lon} for live lookups")
    return float(hp["lat"]), float(hp["lon"])


def _clean_url(value) -> str:
    from urllib.parse import urlsplit
    url = str(value or "").strip()
    host = urlsplit(url).hostname or ""
    if not url.startswith("https://") or len(url) > 500 or " " in url or "." not in host:
        raise AppError("invalid_offer", "each offer needs the https:// page it was seen on")
    return url


def cmd_play_import(conn, args):
    """Store offers the user saw on a real booking page. Nothing is fetched or inferred."""
    a = actor(conn, args)
    raw = args.offers
    if args.file:
        path = (util.home() / args.file).resolve()
        if util.home().resolve() not in path.parents:
            raise AppError("invalid_file", "--file must be inside the workspace")
        raw = path.read_text()
    try:
        offers = json.loads(raw or "")
    except ValueError:
        raise AppError("invalid_offer", "--offers must be a JSON list of offers")
    if isinstance(offers, dict):
        offers = [offers]
    if not isinstance(offers, list) or not 1 <= len(offers) <= 20:
        raise AppError("invalid_offer", "supply between 1 and 20 offers")
    prefs = load_config("preferences")
    stored = []
    with db.tx(conn):
        n = conn.execute("SELECT COUNT(*) FROM supplied_offers").fetchone()[0]
        for o in offers:
            if not isinstance(o, dict):
                raise AppError("invalid_offer", "each offer must be an object")
            name = " ".join(str(o.get("course_name") or "").split())[:120]
            src = " ".join(str(o.get("source_name") or "").split())[:60]
            if not name or not src or not o.get("date") or not o.get("time"):
                raise AppError("invalid_offer",
                               "each offer needs course_name, date, time and source_name")
            start = util.parse_dt(f"{util.parse_date(str(o['date'])).isoformat()}T"
                                  f"{util.parse_time(str(o['time'])).strftime('%H:%M')}")
            flags = []
            price = fees = None
            if o.get("price_usd") not in (None, ""):
                price = util.usd_to_cents(str(o["price_usd"]))
            else:
                flags.append("missing_price")
            included = o.get("fees_included") is True
            if not included and o.get("fees_usd") not in (None, ""):
                fees = util.usd_to_cents(str(o["fees_usd"]))
            elif not included:
                flags.append("fees_unknown")
            holes = o.get("holes") if o.get("holes") in (9, 18) else None
            players = o.get("players") if o.get("players") in (1, 2, 3, 4) else None
            if o.get("observed_at"):
                seen = util.parse_dt(str(o["observed_at"])).isoformat()
                seen_basis = "time stated by the user"
            else:
                seen, seen_basis = util.real_now().isoformat(), "time the offer was supplied"
            dist, coords, dist_basis = None, None, None
            if isinstance(o.get("distance_miles"), (int, float)) and 0 <= o["distance_miles"] <= 500:
                dist, dist_basis = float(o["distance_miles"]), "as shown on the source (from its own search location)"
            else:
                match = live.find_course(name)
                if match:
                    dist, coords = match["distance_miles"], {"lat": match["lat"], "lon": match["lon"]}
                    dist_basis = f"straight-line from home point to '{match['course_name']}' ({live.OSM_SOURCE})"
            how = " ".join(str(o.get("supplied_as") or "not stated").split())[:40]
            if o.get("url"):
                url = _clean_url(o["url"])
            elif "screenshot" in how.lower():
                url = None    # a phone-app screenshot has no page link; say so, do not invent one
                flags.append("no_page_link")
            else:
                raise AppError("invalid_offer", "each offer needs the https:// page it was seen on "
                               "(only a screenshot may omit it: set supplied_as to 'app screenshot')")
            n += 1
            oid = f"us-{n}"
            rec = {"course_name": name, "start_at": start.isoformat(), "price_cents": price,
                   "fees_cents": fees, "fees_included": included, "holes": holes, "players": players,
                   "source_name": src, "url": url, "observed_at": seen,
                   "observed_at_basis": seen_basis,
                   "destination": " ".join(str(o.get("destination") or prefs["home_destination"]).lower().split()),
                   "distance_miles": dist, "distance_basis": dist_basis, "coords": coords,
                   "supplied_as": how,
                   "notes": o.get("notes"), "flags": flags}
            conn.execute("INSERT INTO supplied_offers VALUES (?,?,?,?)",
                         (oid, util.real_now().isoformat(), a["id"], json.dumps(rec, sort_keys=True)))
            db.audit(conn, a["id"], "offer.supplied", f"offer:{oid}", source=src)
            stored.append(oid)
    provider = get_provider("supplied", conn)
    return {"stored": [ranking.describe(provider.get(i)) for i in stored],
            "data_status": "user-supplied", "label": SUPPLIED_LABEL,
            "not_filled_in": "anything the page did not show stays unknown",
            "next": "rank them with `play deals --source supplied` (add --from/--to for other dates)"}


def cmd_play_offers(conn, args):
    if args.clear:
        actor(conn, args)
        with db.tx(conn):
            n = conn.execute("DELETE FROM supplied_offers").rowcount
        return {"cleared": n}
    provider = get_provider("supplied", conn)
    return {"offers": [ranking.describe(t) for t in provider.all()],
            "data_status": "user-supplied", "label": SUPPLIED_LABEL}


def _operator_only(what: str):
    if os.environ.get("SUNDAY_CLUB_OPERATOR") != "1":
        raise AppError("live_lookup_outside_sandbox",
                       f"{what} needs the network, and this tool has none here by design. "
                       "Use the live_lookup tool; its results are then readable with "
                       "`weather show` and `play courses`.")


def cmd_live_courses(conn, args):
    _operator_only("course lookup")
    lat, lon = _home_point(load_config("preferences"))
    return live.courses(lat, lon, args.radius_miles, args.response_file)


def cmd_live_weather(conn, args):
    _operator_only("a forecast")
    day = util.parse_date(args.date)
    match = live.find_course(args.course)
    if not match:
        raise AppError("course_not_found",
                       f"{args.course!r} is not among the looked-up courses; run the course lookup first")
    return live.forecast(match["lat"], match["lon"], day, match["course_name"])


def cmd_play_courses(conn, args):
    cached = live.read_cache("courses.json")
    if not cached:
        return {"available": False, "note": "no course lookup on file yet; use the live_lookup tool (courses)"}
    cached["courses"] = cached["courses"][:util.check_int(args.limit, "limit", 1, 60)]
    return cached


def cmd_weather_show(conn, args):
    day = util.parse_date(args.date)
    match = live.find_course(args.course)
    w = live.cached_forecast(match["course_name"] if match else args.course, day)
    return w or {"available": False, "data_status": "none",
                 "note": "no recent live forecast on file for that course and date; "
                         "use the live_lookup tool (weather)"}


def cmd_play_search(conn, args):
    d1, d2 = date_range(args)
    provider = get_provider(args.provider, conn)
    found = provider.search(destination(args), d1, d2)
    upcoming = [t for t in found if t.start_at > _clock(provider)]
    out = ranking.rank(upcoming, criteria(args), limit=util.check_int(args.limit, "limit", 1, 10))
    if len(upcoming) < len(found):
        out["excluded_by_reason"]["already_started"] = len(found) - len(upcoming)
    out.update(
        provider=provider.name, **_provenance(provider),
        query={"destination": destination(args), "from": d1.isoformat(), "to": d2.isoformat(),
               "budget_usd_per_player": args.budget_usd, "group_size": args.group_size or 1},
    )
    if not found:
        out["note"] = (f"no {provider.name} offers for that destination/date range; "
                       f"destinations on file: {provider.destinations()}")
    return out


def cmd_play_deals(conn, args):
    """Proactive discovery: the owner's saved preferences for the coming weekend."""
    from datetime import timedelta
    prefs = load_config("preferences")
    if args.date_from and args.date_to:
        d1, d2 = util.parse_date(args.date_from), util.parse_date(args.date_to)
    else:
        today = (util.real_now() if args.source == "supplied" else util.now()).date()
        d1 = today + timedelta(days=(5 - today.weekday()) % 7)   # the coming Saturday
        d1 = today if today.weekday() == 6 else d1               # on Sunday: today
        d2 = d1 if d1.weekday() == 6 else d1 + timedelta(days=1)
    win = prefs.get("preferred_tee_window", {})
    group = util.check_int(prefs.get("default_group_size", 4), "group size", 1, 4)
    c = ranking.Criteria(
        budget_cents=util.usd_to_cents(prefs["default_budget_usd"]),
        earliest=util.parse_time(win["earliest"]) if win.get("earliest") else None,
        latest=util.parse_time(win["latest"]) if win.get("latest") else None,
        desired=util.parse_time(win["desired"]) if win.get("desired") else None,
        max_distance_miles=prefs.get("max_distance_miles"), group_size=group,
        holes=prefs.get("holes"), walking=False)
    provider = get_provider(args.source, conn)
    dest = " ".join(str(prefs["home_destination"]).lower().split())
    found = provider.search(dest, d1, d2)
    upcoming = [t for t in found if t.start_at > _clock(provider)]
    out = ranking.rank(upcoming, c, limit=3)
    if len(upcoming) < len(found):
        out["excluded_by_reason"]["already_started"] = len(found) - len(upcoming)
    out.update(
        provider=provider.name, **_provenance(provider),
        using="the owner's saved preferences (" + prefs["_config_file"] + ")",
        query={"destination": dest, "from": d1.isoformat(), "to": d2.isoformat(),
               "budget_usd_per_player": prefs["default_budget_usd"], "group_size": group,
               "desired": win.get("desired")},
        **({"hint": "nothing on those dates; the sample data follows the tool's own calendar. "
                    "Run `play deals` again with no --from/--to."}
           if provider.name == "fixture" and not found and args.date_from else {}),
        next_action="If the owner says yes: `club propose --tee-time <id of their pick>` "
                    "then `club invite --players ...`.")
    return out


def cmd_club_propose(conn, args):
    a = actor(conn, args)
    t = provider_for(args.tee_time, conn).get(args.tee_time)
    if not t:
        raise AppError("tee_time_not_found", f"no tee time {args.tee_time!r}")
    return rsvp.propose(conn, a, t)


def _round_id(conn, args) -> str:
    rid = getattr(args, "round", None) or rsvp.current_round_id(conn)
    if not rid:
        raise AppError("no_round", "no round exists yet")
    return rid


def cmd_club_invite(conn, args):
    players = [util.check_id(p.strip(), "player id") for p in args.players.split(",") if p.strip()]
    transport = args.transport or (
        "agent_channel" if db.setting(conn, "require_channel_context") == "1"
        and not rsvp.demo_crew(conn) else "simulated")
    return rsvp.invite(conn, actor(conn, args), _round_id(conn, args), players, transport)


def cmd_club_rsvp(conn, args):
    return rsvp.respond(conn, actor(conn, args), _round_id(conn, args), args.answer)


def cmd_club_simulate(conn, args):
    """Demo crew: the host has synthetic guests reply, e.g. --replies blair:in,alex:out."""
    steps = []
    for part in (args.replies or "").split(","):
        if not part.strip():
            continue
        pid, sep, answer = part.strip().partition(":")
        if not sep or not answer.strip():
            raise AppError("invalid_replies",
                           "give replies as player:in or player:out, comma-separated")
        steps.append((util.check_id(pid.strip().lower(), "player id"), answer.strip().lower()))
    return rsvp.simulate(conn, actor(conn, args), _round_id(conn, args), steps)


def cmd_club_status(conn, args):
    return rsvp.status(conn, _round_id(conn, args))


def cmd_club_set_price(conn, args):
    return rsvp.update_price(conn, actor(conn, args), _round_id(conn, args),
                             util.usd_to_cents(args.price_usd), args.basis)


def cmd_club_outbox(conn, args):
    rows = [dict(r) for r in conn.execute("SELECT * FROM outbox ORDER BY id")]
    return {"label": "SIMULATED OUTBOX: none of these were delivered", "messages": rows}


def cmd_approval_request(conn, args):
    a = actor(conn, args)
    if not a["is_owner"]:
        raise AppError("not_owner", "only the owner can request approval")
    return approvals.request(conn, a, _round_id(conn, args))


def cmd_approval_grant(conn, args):
    return approvals.decide(conn, actor(conn, args), _round_id(conn, args), args.fingerprint, True)


def cmd_approval_reject(conn, args):
    return approvals.decide(conn, actor(conn, args), _round_id(conn, args), args.fingerprint, False)


def cmd_approval_status(conn, args):
    return approvals.status(conn, _round_id(conn, args))


def cmd_handoff(conn, args):
    return approvals.handoff(conn, actor(conn, args), _round_id(conn, args))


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
            db.audit(conn, actor(conn, args)["id"], "trip.saved", f"trip:{trip_id}", feasible=plan["feasible"])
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


def round_context(conn, args) -> dict:
    """The one context every skill shares: an explicit course/date if given,
    otherwise the upcoming round. Returns course, destination, day, traits."""
    day = util.parse_date(args.date) if getattr(args, "date", None) else None
    if getattr(args, "course", None):
        tee = (get_provider().find_course(args.course, day)
               or get_provider("supplied", conn).find_course(args.course, day))
        real = None if tee else live.find_course(args.course)
        if real and day:
            return {"basis": "real course you named", "course": real["course_name"],
                    "destination": None, "day": day, "date_assumed": False, "traits": []}
        if not tee:
            raise AppError("course_not_found", f"no course matching {args.course!r} in the data")
        return {"basis": "course you named", "course": tee.course_name,
                "destination": tee.destination, "day": day or tee.start_at.date(),
                "date_assumed": day is None, "traits": list(tee.course_traits)}
    if getattr(args, "destination", None) and day:
        return {"basis": "destination and date you named", "course": None,
                "destination": destination(args), "day": day, "date_assumed": False,
                "traits": []}
    rid = getattr(args, "round", None) or rsvp.current_round_id(conn)
    if not rid:
        return {"basis": "no round planned and no course named", "course": None,
                "destination": None, "day": day, "date_assumed": False, "traits": []}
    r = conn.execute("SELECT * FROM rounds WHERE id = ?", (rid,)).fetchone()
    if not r:
        raise AppError("round_not_found", f"no round {rid!r}")
    tee = provider_for(r["tee_time_id"], conn).get(r["tee_time_id"])
    return {"basis": "your upcoming round", "course": r["course_name"],
            "destination": r["destination"], "day": util.parse_dt(r["start_at"]).date(),
            "date_assumed": False, "traits": list(tee.course_traits) if tee else []}


def cmd_train_plan(conn, args):
    ctx = round_context(conn, args)
    focus = [f.strip() for f in args.focus.split(",") if f.strip()] if args.focus else None
    profile = load_config("golf-profile")
    out = train.plan(profile, args.minutes, focus, ctx["traits"])
    out.update(context=ctx["basis"], for_course=ctx["course"], course_traits=ctx["traits"],
               profile_file=profile["_config_file"])
    return out


def cmd_style_outfit(conn, args):
    ctx = round_context(conn, args)
    wardrobe = load_config("wardrobe")
    weather = (style.weather_for(ctx["destination"], ctx["day"], ctx["course"])
               if (ctx["destination"] or ctx["course"]) and ctx["day"] else
               {"available": False, "data_status": "none",
                "note": "no round is planned; name a course or a destination and date"})
    out = style.outfit(wardrobe["items"], weather)
    out.update(context=ctx["basis"], for_course=ctx["course"], destination=ctx["destination"],
               date=ctx["day"].isoformat() if ctx["day"] else None,
               date_assumed=ctx["date_assumed"], wardrobe_file=wardrobe["_config_file"])
    return out


_PLAIN = {
    "round.proposed": "round proposed", "rsvp.host_seated": "host seated",
    "invite.recorded": "invited", "invite.refused": "invitation refused (not an approved recipient)",
    "rsvp.in": "replied IN", "rsvp.out": "replied OUT", "rsvp.promoted": "promoted from the waitlist",
    "round.price_changed": "price changed", "approval.request": "approval requested",
    "approval.approved": "approved by the owner", "approval.rejected": "rejected by the owner",
    "approval.invalidated": "approval invalidated", "approval.stale": "stale approval refused",
    "handoff.issued": "manual booking handoff issued", "trip.saved": "trip plan saved",
    "auth.rejected": "unknown sender refused",
    "auth.impersonation_refused": "attempt to act as someone else refused",
    "auth.no_trusted_sender": "request without a channel identity refused",
}


def cmd_activity(conn, args):
    """What has actually been committed recently. Use after an interrupted turn."""
    since = util.now().timestamp() - 60 * util.check_int(args.minutes, "minutes", 1, 10080)
    events = []
    for row in db.audit_rows(conn, 200):
        if util.parse_dt(row["at"]).timestamp() < since or row["action"] == "state.reset":
            continue
        who = row["detail"].get("player") or row["actor"]
        text = f"{who}: {_PLAIN.get(row['action'], row['action'])}"
        if row["to_state"] and row["action"].startswith(("rsvp.", "round.price")):
            text += f" -> {row['to_state']}"
        events.append({"at": row["at"], "what": text})
    rid = rsvp.current_round_id(conn)
    return {"committed_events": events,
            "current_round": rsvp.status(conn, rid) if rid else None,
            "note": "These changes are already saved. Do not repeat them; report them."}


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

    s = sub.add_parser("reset"); s.add_argument("--seed", action="store_true"); s.add_argument("--demo-now"); s.add_argument("--identities"); s.add_argument("--demo-crew", action="store_true"); s.set_defaults(fn=cmd_reset)
    s = sub.add_parser("whoami"); s.set_defaults(fn=cmd_whoami)

    play = sub.add_parser("play").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = play.add_parser("search"); search_args(s)
    s.add_argument("--limit", type=int, default=5); s.set_defaults(fn=cmd_play_search)

    s = play.add_parser("deals"); s.add_argument("--from", dest="date_from")
    s.add_argument("--source", default="fixture", choices=("fixture", "supplied"))
    s.add_argument("--to", dest="date_to"); s.set_defaults(fn=cmd_play_deals)
    s = play.add_parser("import"); s.add_argument("--offers"); s.add_argument("--file")
    s.set_defaults(fn=cmd_play_import)
    s = play.add_parser("offers"); s.add_argument("--clear", action="store_true")
    s.set_defaults(fn=cmd_play_offers)
    s = play.add_parser("courses"); s.add_argument("--limit", type=int, default=15)
    s.set_defaults(fn=cmd_play_courses)

    lv = sub.add_parser("live").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = lv.add_parser("courses"); s.add_argument("--radius-miles", type=float, default=25)
    s.add_argument("--response-file", help="parse an Overpass response already downloaded")
    s.set_defaults(fn=cmd_live_courses)
    s = lv.add_parser("weather"); s.add_argument("--course", required=True)
    s.add_argument("--date", required=True); s.set_defaults(fn=cmd_live_weather)
    wx = sub.add_parser("weather").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = wx.add_parser("show"); s.add_argument("--course", required=True)
    s.add_argument("--date", required=True); s.set_defaults(fn=cmd_weather_show)

    club = sub.add_parser("club").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = club.add_parser("propose"); s.add_argument("--tee-time", required=True)
    s.add_argument("--provider", help="ignored: the id says where the offer came from")
    s.set_defaults(fn=cmd_club_propose)
    s = club.add_parser("invite"); s.add_argument("--round")
    s.add_argument("--players", required=True, help="comma-separated player ids")
    s.add_argument("--transport"); s.set_defaults(fn=cmd_club_invite)
    s = club.add_parser("rsvp"); s.add_argument("--round")
    s.add_argument("--answer", required=True); s.set_defaults(fn=cmd_club_rsvp)
    s = club.add_parser("simulate"); s.add_argument("--round")
    s.add_argument("--replies", required=True, help="player:in|out, comma-separated, in order")
    s.set_defaults(fn=cmd_club_simulate)
    s = club.add_parser("status"); s.add_argument("--round"); s.set_defaults(fn=cmd_club_status)
    s = club.add_parser("set-price"); s.add_argument("--round")
    s.add_argument("--price-usd", required=True)
    s.add_argument("--basis", help="all_in (fees included) or green_fee (fees on top)"); s.set_defaults(fn=cmd_club_set_price)
    s = club.add_parser("outbox"); s.set_defaults(fn=cmd_club_outbox)

    appr = sub.add_parser("approval").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = appr.add_parser("request"); s.add_argument("--round")
    s.set_defaults(fn=cmd_approval_request)
    for name, fn in (("grant", cmd_approval_grant), ("reject", cmd_approval_reject)):
        s = appr.add_parser(name); s.add_argument("--round")
        s.add_argument("--fingerprint", required=True); s.set_defaults(fn=fn)
    s = appr.add_parser("status"); s.add_argument("--round"); s.set_defaults(fn=cmd_approval_status)

    s = sub.add_parser("handoff"); s.add_argument("--round"); s.set_defaults(fn=cmd_handoff)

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
    s.add_argument("--focus"); s.add_argument("--round"); s.add_argument("--course")
    s.add_argument("--date"); s.set_defaults(fn=cmd_train_plan)

    st = sub.add_parser("style").add_subparsers(dest="sub", required=True, parser_class=Parser)
    s = st.add_parser("outfit"); s.add_argument("--round"); s.add_argument("--destination")
    s.add_argument("--course")
    s.add_argument("--date"); s.set_defaults(fn=cmd_style_outfit)

    s = sub.add_parser("brief"); s.add_argument("--round"); s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("activity"); s.add_argument("--minutes", type=int, default=60)
    s.set_defaults(fn=cmd_activity)
    s = sub.add_parser("audit"); s.add_argument("--limit", type=int, default=50)
    s.set_defaults(fn=cmd_audit)
    return p


GUEST_COMMANDS = (cmd_whoami, cmd_club_rsvp, cmd_club_status)


def run(argv: list[str]) -> tuple[int, dict]:
    try:
        # --channel/--sender are global options; accept them anywhere on the line.
        argv, front, i = list(argv), [], 0
        while i < len(argv):
            if argv[i] in ("--channel", "--sender") and i + 1 < len(argv):
                front += argv[i:i + 2]
                del argv[i:i + 2]
            else:
                i += 1
        args = build_parser().parse_args(front + argv)
        conn = db.connect()
        try:
            # Operator-set demo clock (reset --demo-now): keeps the dated fixture
            # weekend in the future so the demo is reproducible on any day.
            demo_now = None if os.environ.get("SUNDAY_CLUB_NOW") else db.setting(conn, "demo_now")
            if demo_now:
                os.environ["SUNDAY_CLUB_NOW"] = demo_now
            try:
                guest_gate(conn, args)
                result = args.fn(conn, args)
            finally:
                if demo_now:
                    os.environ.pop("SUNDAY_CLUB_NOW", None)
            if demo_now and args.fn is not cmd_reset:
                result["clock"] = f"DEMO CLOCK: the tool's 'now' is pinned to {demo_now} PT"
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
