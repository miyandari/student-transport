from types import SimpleNamespace

from app.services.route_geometry import coordinates, project, route_segments, station_positions


def line(*points):
    return {"type": "LineString", "coordinates": list(points)}


def stop(lat, lon):
    return SimpleNamespace(latitude=lat, longitude=lon)


def test_projection_and_remaining_distance():
    segments = route_segments(line((48.0, 36.0), (48.01, 36.0), (48.01, 36.01)))
    distance, along = project(segments, 36.005, 48.01)
    assert distance < 1
    assert along > 1400
    positions = station_positions(segments, [stop(36.0, 48.0), stop(36.01, 48.01)])
    assert positions[1][1] - along > 500


def test_off_route_distance_and_invalid_geometry():
    segments = route_segments(line((48.0, 36.0), (48.01, 36.0)))
    distance, _ = project(segments, 36.001, 48.005)
    assert 105 < distance < 115
    assert not coordinates({"type": "LineString", "coordinates": [[200, 0], [0, 0]]})
    assert not route_segments(line((48.0, 36.0), (48.0, 36.0)))


def test_stop_projection_respects_declared_order():
    segments = route_segments(line((48, 36), (48.01, 36), (48.01, 36.01), (48, 36.01)))
    positions = station_positions(segments, [stop(36, 48), stop(36.01, 48.01), stop(36.01, 48)])
    assert positions[0][1] <= positions[1][1] <= positions[2][1]
