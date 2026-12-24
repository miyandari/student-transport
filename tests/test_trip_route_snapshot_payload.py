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
