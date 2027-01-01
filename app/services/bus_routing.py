"""Bus route calculation using Valhalla's bus costing profile."""
import json
import math
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException

# The public demo is suitable for evaluation. Set VALHALLA_URL to a managed
# instance for production use.
DEFAULT_VALHALLA_URL = "https://valhalla1.openstreetmap.de"


def distance_to_line_m(lat: float, lng: float, coordinates: list) -> float:
    scale = math.cos(math.radians(lat))
    best = float("inf")
    for a, b in zip(coordinates, coordinates[1:]):
        ax, ay = (a[0] - lng) * scale, a[1] - lat
        bx, by = (b[0] - lng) * scale, b[1] - lat
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        t = max(0, min(1, -(ax * dx + ay * dy) / length)) if length else 0
        best = min(best, math.hypot(ax + t * dx, ay + t * dy) * 111320)
    return best


def violates_direction(coordinates: list, rule: list) -> bool:
    """Detect sustained travel along a forbidden directed section."""
    matched = 0.0
    for a, b in zip(coordinates, coordinates[1:]):
        lat, lng = (a[1] + b[1]) / 2, (a[0] + b[0]) / 2
        scale = math.cos(math.radians(lat))
        dx, dy = (b[0] - a[0]) * scale, b[1] - a[1]
        length = math.hypot(dx, dy)
        if not length:
            continue
        for c, d in zip(rule, rule[1:]):
            ex, ey = (d[0] - c[0]) * scale, d[1] - c[1]
            el = math.hypot(ex, ey)
            if not el or (dx * ex + dy * ey) / (length * el) < 0.8:
                continue
            t = max(0, min(1, (((lng - c[0]) * scale) * ex + (lat - c[1]) * ey) / (el * el)))
            if math.hypot((lng - c[0]) * scale - t * ex, lat - c[1] - t * ey) * 111320 < 10:
                matched += min(length * 111320, 30)
                break
    return matched >= 20


def section_avoid_points(rule: list) -> list:
    lengths = [0.0]
    for a, b in zip(rule, rule[1:]):
        lengths.append(lengths[-1] + math.hypot((b[0] - a[0]) * math.cos(math.radians(a[1])), b[1] - a[1]) * 111320)
    total = lengths[-1]
    if total < 40:
        return []
    count = min(20, max(1, math.ceil((total - 40) / 30)))
    points = []
    i = 1
    for j in range(count + 1):
        target = 20 + (total - 40) * j / count
        while i < len(lengths) - 1 and lengths[i] < target:
            i += 1
        t = (target - lengths[i - 1]) / (lengths[i] - lengths[i - 1] or 1)
        a, b = rule[i - 1], rule[i]
        points.append((a[1] + t * (b[1] - a[1]), a[0] + t * (b[0] - a[0])))
    return points


def calculate_bus_route(points: list[tuple[float, float]], excluded: list[tuple[float, float]] | None = None,
                        direction_rules: list[list] | None = None) -> dict:
    """Points are (latitude, longitude), in the order requested."""
    url = os.environ.get("VALHALLA_URL", DEFAULT_VALHALLA_URL).rstrip("/") + "/route"
    payload = {
        "locations": [
            {"lat": lat, "lon": lng, "type": "break_through" if 0 < i < len(points) - 1 else "break"}
            for i, (lat, lng) in enumerate(points)
        ],
        "costing": "bus",
        "costing_options": {"bus": {
            "use_living_streets": 0,
            "use_tracks": 0,
            "service_penalty": 60,
            "service_factor": 4,
            "maneuver_penalty": 20,
            "exclude_unpaved": True,
        }},
        "format": "osrm",
        "shape_format": "geojson",
    }
    if excluded:
        payload["exclude_locations"] = [{"lat": lat, "lon": lng} for lat, lng in excluded]
    request = Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                      headers={"Content-Type": "application/json", "X-Client-Id": "hammasir-admin"})
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
        routes = result.get("routes") or []
        geometry = routes[0].get("geometry") if routes else None
        coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
        if not isinstance(coordinates, list) or not 2 <= len(coordinates) <= 20000:
            raise ValueError("Invalid route geometry")
        if any(not isinstance(p, list) or len(p) < 2 or
               not isinstance(p[0], (int, float)) or not isinstance(p[1], (int, float)) or
               not -180 <= p[0] <= 180 or not -90 <= p[1] <= 90 for p in coordinates):
            raise ValueError("Invalid route coordinates")
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="مسیریاب اتوبوس پاسخ معتبر نداد. نقاط را بررسی کنید یا بعداً دوباره تلاش کنید.") from exc
    if excluded and any(distance_to_line_m(lat, lng, coordinates) < 12 for lat, lng in excluded):
        raise HTTPException(status_code=422, detail="مسیر جایگزین از محدوده ممنوع عبور می‌کند. محدوده دیگری انتخاب کنید.")
    bad = [rule for rule in (direction_rules or []) if violates_direction(coordinates, rule)]
    if bad:
        # Valhalla has no per-request directed-edge override. Retry by avoiding
        # the offending roads, then verify the result against the direction rules.
        avoid = list(excluded or [])
        for rule in bad:
            avoid.extend(section_avoid_points(rule))
        if len(avoid) > 50:
            raise HTTPException(status_code=422, detail="تعداد محدودیت‌ها زیاد است. بخش کوتاه‌تری انتخاب کنید.")
        retry = calculate_bus_route(points, avoid)
        if any(violates_direction(retry["geometry"]["coordinates"], rule) for rule in direction_rules or []):
            raise HTTPException(status_code=422, detail="مسیر سازگار با جهت مجاز پیدا نشد.")
        return retry
    return {"geometry": {"type": "LineString", "coordinates": coordinates}, "profile": "bus"}
