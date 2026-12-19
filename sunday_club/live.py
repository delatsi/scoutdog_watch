"""Live lookups from two public sources that permit automated reads.

- Courses: OpenStreetMap via the public Overpass API (data (c) OpenStreetMap
  contributors, ODbL). Gives real course names and locations. No tee times.
- Weather: US National Weather Service API (public domain forecast).

No tee-time source is queried here: none is cleared for automated access.
Network calls run only from the operator side; the agent's sandbox has no
egress and reads the cached results written under data/live/.
"""
from __future__ import annotations

import json
import math
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

from . import util
from .util import AppError

ALLOWED_HOSTS = {"api.weather.gov", "overpass-api.de"}
USER_AGENT = "SundayClub-Demo/0.3 (hobby golf planner; low volume)"
OSM_SOURCE = "OpenStreetMap via Overpass API (© OpenStreetMap contributors, ODbL)"
NWS_SOURCE = "US National Weather Service forecast (api.weather.gov, public domain)"
CACHE_MAX_AGE_HOURS = 6


def utc_now() -> str:
    """Real wall-clock time. The demo clock never applies to live data."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def fetch_json(url: str, data: bytes | None = None) -> dict:
    host = urllib.parse.urlsplit(url).hostname
    if not url.startswith("https://") or host not in ALLOWED_HOSTS:
        raise AppError("live_host_not_allowed", f"live lookups may not call {host!r}")
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": USER_AGENT, "Accept": "application/geo+json, application/json"})
    last = None
    for attempt in range(3):   # shared public services get busy; retry slowly, never hammer
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.loads(resp.read(8_000_000))
        except Exception as e:  # reported if it keeps failing, never papered over
            last = e
            if attempt < 2:
                time.sleep(12 * (attempt + 1))
    raise AppError("live_source_unavailable",
                   f"{host} did not answer after 3 tries: {type(last).__name__}: {last}")


def miles_between(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return round(3958.8 * 2 * math.asin(math.sqrt(a)), 1)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:60]


def cache_dir():
    d = util.home() / "data" / "live"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_cache(name: str) -> dict | None:
    p = cache_dir() / name
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def age_hours(iso: str) -> float:
    then = datetime.fromisoformat(iso)
    return (datetime.now(timezone.utc) - then).total_seconds() / 3600


# ---- courses --------------------------------------------------------------

def courses(lat: float, lon: float, radius_miles: float, response_file=None) -> dict:
    """Real golf courses near a point. Names and locations only.

    ``response_file``: an Overpass response the operator already downloaded for
    this point (the shared server is often busy); its file time is the retrieval time.
    """
    radius_m = int(min(radius_miles, 60) * 1609.34)
    q = (f'[out:json][timeout:30];(way["leisure"="golf_course"]["name"](around:{radius_m},{lat},{lon});'
         f'relation["leisure"="golf_course"]["name"](around:{radius_m},{lat},{lon}););out center tags;')
    retrieved = None
    if response_file:
        raw = json.loads(open(response_file).read())
        if "openstreetmap" not in str(raw.get("osm3s", {}).get("copyright", "")).lower():
            raise AppError("invalid_response", "that file is not an Overpass API response")
        import os
        retrieved = datetime.fromtimestamp(os.path.getmtime(response_file), timezone.utc
                                           ).replace(microsecond=0).isoformat()
        return _courses_out(raw, lat, lon, radius_miles, retrieved,
                            "response downloaded separately by the operator, then parsed")
    try:
        raw = fetch_json("https://overpass-api.de/api/interpreter",
                         urllib.parse.urlencode({"data": q}).encode())
    except AppError as e:
        kept = read_cache("courses.json")
        if kept:   # the shared server is often busy; course locations rarely change
            kept["served_from"] = (f"saved lookup from {kept['retrieved_at']}; "
                                   f"a fresh lookup failed just now ({e.message})")
            return kept
        raise
    return _courses_out(raw, lat, lon, radius_miles, utc_now(), "fetched by the tool")


def _courses_out(raw, lat, lon, radius_miles, retrieved_at, how) -> dict:
    seen, rows = set(), []
    for el in raw.get("elements", []):
        tags, c = el.get("tags", {}), el.get("center") or {}
        name = " ".join(str(tags.get("name", "")).split())[:120]
        if not name or name.lower() in seen or "lat" not in c:
            continue
        seen.add(name.lower())
        site = tags.get("website") or tags.get("contact:website")
        rows.append({
            "course_name": name, "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
            "distance_miles": miles_between(lat, lon, c["lat"], c["lon"]),
            "website": site if isinstance(site, str) and site.startswith("https://") else None,
            "access": tags.get("access"), "holes": tags.get("golf:course") or tags.get("holes"),
        })
    rows.sort(key=lambda r: (r["distance_miles"], r["course_name"]))
    out = {"data_status": "live-observed", "source": OSM_SOURCE, "retrieved_at": retrieved_at,
           "retrieval": how, "osm_data_as_of": raw.get("osm3s", {}).get("timestamp_osm_base"),
           "center": {"lat": lat, "lon": lon}, "radius_miles": radius_miles,
           "distance_basis": "straight-line miles from the home point, computed",
           "tee_times": "NOT INCLUDED: this source lists courses, not tee times or prices",
           "courses": rows}
    (cache_dir() / "courses.json").write_text(json.dumps(out, indent=1))
    return out


def find_course(name: str) -> dict | None:
    """Best cached course whose name matches. None if not looked up yet."""
    cached = read_cache("courses.json")
    if not cached:
        return None
    want = set(slug(name).split("-")) - {"golf", "course", "club", "the", "links", "park", "at", "gc"}
    best, best_n = None, 0
    for c in cached["courses"]:
        have = set(slug(c["course_name"]).split("-"))
        n = len(want & have)
        if want and n == len(want) and n > best_n:
            best, best_n = c, n
    return best


# ---- weather --------------------------------------------------------------

def _pct(v):
    return v.get("value") if isinstance(v, dict) else None


def _mph(text) -> int | None:
    nums = [int(n) for n in re.findall(r"\d+", str(text or ""))]
    return max(nums) if nums else None


def forecast(lat: float, lon: float, day: date, place: str) -> dict:
    """NWS forecast for one day at a point. Forecasts reach about seven days."""
    point = fetch_json(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}")
    url = point["properties"]["forecast"]
    periods = fetch_json(url)["properties"]["periods"]
    todays = [p for p in periods if p["startTime"][:10] == day.isoformat()]
    daytime = next((p for p in todays if p["isDaytime"]), None)
    night = next((p for p in periods if not p["isDaytime"]
                  and p["startTime"][:10] in (day.isoformat(),)), None)
    base = {"data_status": "live-observed", "source": NWS_SOURCE, "source_url": url,
            "retrieved_at": utc_now(), "place": place, "lat": lat, "lon": lon,
            "date": day.isoformat()}
    if not daytime:
        out = {**base, "available": False,
               "note": f"the forecast does not cover the daytime of {day.isoformat()} "
                       f"(it runs {periods[0]['startTime'][:10]} to {periods[-1]['startTime'][:10]})"}
    else:
        high = daytime["temperature"]
        low = night["temperature"] if night else None
        out = {**base, "available": True,
               "label": f"LIVE FORECAST: National Weather Service, retrieved {base['retrieved_at']}; forecasts change",
               "high_f": high, "low_f": low if low is not None else high - 10,
               "low_basis": "overnight low after the round" if low is not None
                            else "not in forecast; assumed 10F below the high",
               "rain_chance_pct": _pct(daytime.get("probabilityOfPrecipitation")) or 0,
               "wind_mph": _mph(daytime.get("windSpeed")) or 0,
               "summary": daytime.get("shortForecast"), "period": daytime.get("name")}
    (cache_dir() / f"weather-{slug(place)}-{day.isoformat()}.json").write_text(json.dumps(out, indent=1))
    return out


def cached_forecast(place: str, day: date) -> dict | None:
    """A forecast the operator-side lookup saved recently, or None."""
    w = read_cache(f"weather-{slug(place)}-{day.isoformat()}.json")
    if not w or not w.get("available") or w.get("data_status") != "live-observed":
        return None
    try:
        if age_hours(w["retrieved_at"]) > CACHE_MAX_AGE_HOURS:
            return None
    except (KeyError, ValueError):
        return None
    return w
