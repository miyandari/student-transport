import io
import json
from urllib.error import URLError

import pytest
from fastapi import HTTPException

from app.services import bus_routing


def test_bus_route_uses_bus_profile(monkeypatch):
    captured = {}
    def fake_open(request, timeout):
        captured.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"routes": [{"geometry": {
            "type": "LineString", "coordinates": [[48.49, 36.68], [48.50, 36.69]]
        }}]}).encode())
    monkeypatch.setattr(bus_routing, "urlopen", fake_open)
    result = bus_routing.calculate_bus_route([(36.68, 48.49), (36.685, 48.495), (36.69, 48.50)])
    assert captured["costing"] == "bus"
    assert captured["costing_options"]["bus"]["use_living_streets"] == 0
    assert captured["locations"][1]["type"] == "break_through"
    assert result["geometry"]["coordinates"][0] == [48.49, 36.68]


def test_bus_route_does_not_silently_fall_back_to_car(monkeypatch):
    def fail(*args, **kwargs):
        raise URLError("unavailable")
    monkeypatch.setattr(bus_routing, "urlopen", fail)
    with pytest.raises(HTTPException) as exc:
        bus_routing.calculate_bus_route([(36.68, 48.49), (36.69, 48.50)])
    assert exc.value.status_code == 503


def test_exclusions_are_forwarded_and_rejected_if_route_overlaps(monkeypatch):
    captured = {}
    def fake_open(request, timeout):
        captured.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"routes": [{"geometry": {
            "type": "LineString", "coordinates": [[48.49, 36.68], [48.50, 36.69]]
        }}]}).encode())
    monkeypatch.setattr(bus_routing, "urlopen", fake_open)
    with pytest.raises(HTTPException) as exc:
        bus_routing.calculate_bus_route([(36.68, 48.49), (36.69, 48.50)], [(36.685, 48.495)])
    assert captured["exclude_locations"] == [{"lat": 36.685, "lon": 48.495}]
    assert exc.value.status_code == 422


def test_distance_to_line_distinguishes_parallel_road():
    assert bus_routing.distance_to_line_m(36.681, 48.495, [[48.49, 36.68], [48.50, 36.68]]) > 100


def test_direction_rule_distinguishes_travel_direction():
    line = [[48.49, 36.68], [48.491, 36.68], [48.492, 36.68]]
    assert bus_routing.violates_direction(line, line)
    assert not bus_routing.violates_direction(line, list(reversed(line)))
    assert bus_routing.section_avoid_points([line[0], line[-1]])


def test_direction_rule_retries_without_forbidden_road(monkeypatch):
    line = [[48.49, 36.68], [48.491, 36.68], [48.492, 36.68]]
    alternative = [[48.49, 36.68], [48.49, 36.681], [48.492, 36.681], [48.492, 36.68]]
    requests = []
    def fake_open(request, timeout):
        payload = json.loads(request.data)
        requests.append(payload)
        coords = alternative if 'exclude_locations' in payload else line
        return io.BytesIO(json.dumps({"routes": [{"geometry": {"coordinates": coords}}]}).encode())
    monkeypatch.setattr(bus_routing, 'urlopen', fake_open)
    result = bus_routing.calculate_bus_route([(36.68, 48.49), (36.68, 48.492)], direction_rules=[line])
    assert len(requests) == 2
    assert result['geometry']['coordinates'] == alternative
