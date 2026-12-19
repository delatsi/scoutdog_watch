"""STYLE: an outfit from the wardrobe inventory and labelled weather."""
from __future__ import annotations

import json

from . import util


def weather_for(destination: str | None, day, course: str | None = None) -> dict:
    """A recent live forecast for the course if one is on file; otherwise fixture
    weather for the destination; otherwise an explicit 'unavailable'."""
    if course:
        from . import live
        match = live.find_course(course)
        w = live.cached_forecast(match["course_name"] if match else course, day)
        if w:
            return w
    if not destination:
        return {"available": False, "data_status": "none",
                "note": f"no forecast on file for {course} on {day.isoformat()}"}
    raw = json.loads((util.fixtures_dir() / "weather.json").read_text())
    key = f"{destination.lower()}|{day.isoformat()}"
    row = raw["days"].get(key)
    if not row:
        return {"available": False, "data_status": "none",
                "note": f"no weather on file for {destination} on {day.isoformat()}"}
    return {"available": True, "data_status": "fixture", "source": raw["source"],
            "observed_at": raw["observed_at"],
            "label": "FIXTURE WEATHER: synthetic, not a forecast", **row}


def _pick(wardrobe: list[dict], slot: str, want: list[str]) -> dict | None:
    """First item in the slot carrying the most wanted tags; inventory order breaks ties."""
    items = [i for i in wardrobe if i.get("slot") == slot]
    if not items:
        return None
    return max(items, key=lambda i: len(set(i.get("tags", [])) & set(want)))


def outfit(wardrobe: list[dict], weather: dict) -> dict:
    notes, gaps = [], []
    if not weather.get("available"):
        want, layers = ["mild"], False
        notes.append("No weather data: defaulted to a mild-day outfit with a layer to carry.")
        rain = wind = False
        layers = True
    else:
        low, high = weather["low_f"], weather["high_f"]
        rain = weather.get("rain_chance_pct", 0) >= 40
        wind = weather.get("wind_mph", 0) >= 15
        if high >= 80:
            want = ["hot", "breathable"]
        elif high >= 65:
            want = ["mild"]
        else:
            want = ["cool", "warm_layer"]
        layers = low < 55 or wind
        notes.append(f"Based on {low}-{high}F, {weather.get('rain_chance_pct', 0)}% rain, "
                     f"{weather.get('wind_mph', 0)} mph wind ({weather['label']}).")
    chosen = {}
    for slot in ("top", "bottom", "shoes", "hat"):
        item = _pick(wardrobe, slot, want + (["waterproof"] if rain else []))
        if item:
            chosen[slot] = item["name"]
        else:
            gaps.append(f"no {slot} in the wardrobe inventory")
    if layers:
        item = _pick(wardrobe, "layer", ["wind"] if wind else ["warm_layer"])
        if item:
            chosen["layer"] = item["name"]
        else:
            gaps.append("a layer would help but none is in the inventory")
    if rain:
        item = next((i for i in wardrobe if i.get("slot") == "rain"), None)
        if item:
            chosen["rain"] = item["name"]
        else:
            gaps.append("rain is likely but no rain gear is in the inventory")
    packing = list(chosen.values()) + ["golf glove", "sunscreen", "water bottle", "ball marker"]
    if rain:
        packing.append("extra towel")
    return {
        "kind": "RECOMMENDATION from your own wardrobe inventory; nothing was purchased",
        "outfit": chosen, "notes": notes, "inventory_gaps": gaps, "packing_list": packing,
        "weather": weather,
    }
