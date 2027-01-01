"""Distances and ordered projections on a route's GeoJSON LineString."""
from math import cos, radians, sqrt


def coordinates(geometry):
    if not isinstance(geometry, dict) or geometry.get("type") != "LineString":
        return []
    raw = geometry.get("coordinates") or []
    if len(raw) < 2:
        return []
    try:
        points = [(float(p[1]), float(p[0])) for p in raw if len(p) == 2]
    except (TypeError, ValueError, IndexError):
        return []
    if len(points) != len(raw) or any(not (-90 <= lat <= 90 and -180 <= lon <= 180) for lat, lon in points):
        return []
    return points


def route_segments(geometry):
    points = coordinates(geometry)
    if not points:
        return []
    lat0 = radians(sum(p[0] for p in points) / len(points))
    scale_x = 111195.08 * cos(lat0)
    scale_y = 111195.08
    segments = []
    distance = 0.0
    for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
        dx, dy = (lon2 - lon1) * scale_x, (lat2 - lat1) * scale_y
        length = sqrt(dx * dx + dy * dy)
        if length > 0:
            segments.append((lat1, lon1, dx, dy, length, distance, scale_x, scale_y))
            distance += length
    return segments


def project(segments, lat, lon, minimum=0.0):
    """Return (distance to line, distance along line), in metres."""
    candidates = []
    for a, b, dx, dy, length, start, sx, sy in segments:
        if start + length < minimum:
            continue
        x, y = (lon - b) * sx, (lat - a) * sy
        t = max(0.0, min(1.0, (x * dx + y * dy) / (length * length)))
        t = max(t, min(1.0, max(0.0, (minimum - start) / length)))
        distance = sqrt((x - t * dx) ** 2 + (y - t * dy) ** 2)
        candidates.append((distance, start + t * length))
    return min(candidates, key=lambda item: (item[0], item[1])) if candidates else None


def station_positions(segments, stations):
    """Project stops in their declared order, including routes that cross themselves."""
    positions = []
    minimum = 0.0
    for station in stations:
        if station.latitude is None or station.longitude is None:
            positions.append(None)
            continue
        result = project(segments, station.latitude, station.longitude, minimum)
        positions.append(result)
        if result:
            minimum = result[1]
    return positions

def effective_station(station, overrides):
    """Resolve route-local coordinates without changing the shared station."""
    from types import SimpleNamespace
    point = overrides.get(station.id)
    if not point:
        return station
    return SimpleNamespace(id=station.id, name=station.name, address=station.address,
                           latitude=point["lat"], longitude=point["lng"])


def station_overrides(geometry):
    if not isinstance(geometry, dict):
        return {}
    return {p["station_id"]: p for p in geometry.get("station_overrides", [])}
