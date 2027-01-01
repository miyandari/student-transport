"""Bus route calculation using Valhalla's bus costing profile."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException

# The public demo is suitable for evaluation. Set VALHALLA_URL to a managed
# instance for production use.
DEFAULT_VALHALLA_URL = "https://valhalla1.openstreetmap.de"


def calculate_bus_route(points: list[tuple[float, float]]) -> dict:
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
    return {"geometry": {"type": "LineString", "coordinates": coordinates}, "profile": "bus"}
