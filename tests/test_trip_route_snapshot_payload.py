from types import SimpleNamespace

from app.services.trip_route_snapshot_service import (
    build_route_snapshot_payload,
)


def test_build_route_snapshot_payload_preserves_order_and_route_data():
    route = SimpleNamespace(
        id=12,
        name="مسیر خوابگاه",
        direction="outbound",
        geometry_version=4,
        geometry={
            "type": "LineString",
            "coordinates": [[51.4, 35.7], [51.5, 35.8]],
        },
    )

    station_2 = SimpleNamespace(
        id=202,
        name="ایستگاه دوم",
        address="خیابان اصلی",
        latitude=35.71,
        longitude=51.41,
    )
    station_1 = SimpleNamespace(
        id=201,
        name="ایستگاه اول",
        address=None,
        latitude=35.70,
        longitude=51.40,
    )

    route_stations = [
        SimpleNamespace(
            id=32,
            station=station_2,
            stop_order=2,
            estimated_minutes_from_start=8,
            stop_duration_seconds=30,
        ),
        SimpleNamespace(
            id=31,
            station=station_1,
            stop_order=1,
            estimated_minutes_from_start=0,
            stop_duration_seconds=20,
        ),
    ]

    payload = build_route_snapshot_payload(route, route_stations)

    assert payload["route_id"] == 12
    assert payload["geometry_version"] == 4
    assert payload["geometry"] == route.geometry
    assert [item["station_id"] for item in payload["stations"]] == [201, 202]
    assert payload["stations"][0]["stop_order"] == 1

def test_route_local_endpoint_does_not_change_shared_station():
    station = SimpleNamespace(id=201, name="ایستگاه", address=None,
                              latitude=35.7, longitude=51.4)
    stop = SimpleNamespace(id=31, station=station, stop_order=1,
                           estimated_minutes_from_start=0, stop_duration_seconds=20)
    route = SimpleNamespace(id=12, name="مسیر", direction="outbound", geometry_version=1,
                            geometry={"type": "LineString", "coordinates": [[51.41, 35.71], [51.5, 35.8]],
                                      "station_overrides": [{"station_id": 201, "lat": 35.71, "lng": 51.41}]})
    payload = build_route_snapshot_payload(route, [stop])
    assert payload["stations"][0]["latitude"] == 35.71
    assert payload["stations"][0]["longitude"] == 51.41
    assert station.latitude == 35.7
    assert station.longitude == 51.4

    route.geometry["station_overrides"] = []
    default = build_route_snapshot_payload(route, [stop])
    assert default["stations"][0]["latitude"] == 35.7
    assert payload["stations"][0]["latitude"] == 35.71
