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
