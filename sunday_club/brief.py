"""BRIEF: one consolidated, clearly labelled digest."""
from __future__ import annotations

import json

from . import approvals, rsvp, style, train, util
from .providers import provider_for


def build(conn, profile: dict, wardrobe: list[dict], round_id: str | None = None) -> dict:
    out = {
        "generated_at": util.now().isoformat(),
        "timezone": util.TZ_NAME,
        "labels": ["All tee times and weather are FIXTURE data (synthetic).",
                   "Nothing has been booked or paid for."],
    }
    rid = round_id or rsvp.latest_round_id(conn)
    if not rid:
        out["round"] = None
        out["summary"] = "No round is planned yet."
    else:
        st = rsvp.status(conn, rid)
        ap = approvals.status(conn, rid)
        start = util.parse_dt(st["round"]["start_at"])
        weather = style.weather_for(st["round"]["destination"], start.date(), st["round"]["course_name"])
        tee = provider_for(st["round"]["tee_time_id"], conn).get(st["round"]["tee_time_id"])
        traits = list(tee.course_traits) if tee else []
        fit = style.outfit(wardrobe, weather)
        out["round"] = st["round"]
        out["rsvp"] = {k: st[k] for k in ("confirmed", "waitlist", "declined", "cancelled",
                                          "no_reply", "seats_open")}
        out["approval"] = {"status": ap["status"], "valid_for_handoff": ap["valid_for_handoff"],
                           "invalidated_reason": ap["invalidated_reason"]}
        out["costs"] = {
            "per_player_known_display": st["round"]["per_player_known_display"],
            "group_total_known_display": st["group_total_known_display"],
            "summary": st["pricing"]["summary"],
            "fees": "included" if st["round"]["fees_cents"] is not None else "UNKNOWN, not included",
        }
        out["weather"] = weather
        real_round = st["round"].get("data_status") == "user-supplied"
        out["labels"] = [
            ("The round is a REAL offer supplied by the user from "
             f"{st['round'].get('source')}, seen {st['round'].get('observed_at')}; not re-checked. "
             "Availability and price may change before booking.") if real_round
            else "The tee time is FIXTURE data (synthetic).",
            weather.get("label") or "No weather data.",
            "Nothing has been booked or paid for."]
        out["practice"] = train.plan(profile, 40, course_traits=traits)
        out["outfit"] = fit["outfit"]
        out["outfit_gaps"] = fit["inventory_gaps"]
        out["packing_list"] = fit["packing_list"]
        out["summary"] = (
            f"UNCONFIRMED PLAN: {st['round']['course_name']} on {st['round']['start_at']}; "
            f"{len(st['confirmed'])}/{st['round']['capacity']} confirmed, "
            f"{len(st['waitlist'])} waitlisted, approval {ap['status']}.")
    trip = conn.execute("SELECT * FROM trips ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
    if trip:
        plan = json.loads(trip["plan"])
        out["trip"] = {
            "trip_id": trip["id"], "feasible": plan["feasible"],
            "status": "UNCONFIRMED PLAN (fixture data)",
            "rounds": [{"course_name": r["course_name"], "start_at": r["start_at"],
                        "total_known_display": r["total_known_display"]}
                       for r in (plan["itinerary"] or {}).get("rounds", [])],
            "total_known_display": (plan["itinerary"] or {}).get("total_known_display"),
        }
    else:
        out["trip"] = None
    return out
