from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.route import Route
from app.models.route_station import RouteStation
from app.models.service import Service
from app.models.station import Station
from app.models.trip import Trip


def build_route_snapshot_payload(
    route: Route,
    route_stations: list[RouteStation],
) -> dict:
    """ساخت payload مستقل مسیر و ایستگاه‌ها برای یک سفر."""
    from app.services.route_geometry import effective_station, station_overrides
    overrides = station_overrides(route.geometry)
    stations = []

    for route_station in sorted(
        route_stations,
        key=lambda item: item.stop_order,
    ):
        station = route_station.station
        if station is None:
            continue
        station = effective_station(station, overrides)

        stations.append(
            {
                "route_station_id": route_station.id,
                "station_id": station.id,
                "name": station.name,
                "address": station.address,
                "latitude": station.latitude,
                "longitude": station.longitude,
                "stop_order": route_station.stop_order,
                "estimated_minutes_from_start": (
                    route_station.estimated_minutes_from_start
                ),
                "stop_duration_seconds": (
                    route_station.stop_duration_seconds
                ),
            }
        )

    return {
        "schema_version": 1,
        "route_id": route.id,
        "route_name": route.name,
        "direction": route.direction,
        "geometry_version": route.geometry_version or 0,
        "geometry": route.geometry,
        "stations": stations,
    }


def get_current_route_snapshot(
    db: Session,
    *,
    route_id: int,
    lock_route: bool = False,
) -> dict | None:
    query = db.query(Route).filter(Route.id == route_id)

    if lock_route:
        query = query.with_for_update()

    route = query.first()
    if route is None:
        return None

    route_stations = (
        db.query(RouteStation)
        .join(
            Station,
            Station.id == RouteStation.station_id,
        )
        .filter(RouteStation.route_id == route.id)
        .order_by(RouteStation.stop_order.asc())
        .all()
    )

    return build_route_snapshot_payload(
        route,
        route_stations,
    )


def create_trip_route_snapshot(
    db: Session,
    *,
    trip: Trip,
) -> dict | None:
    """
    فقط یک‌بار در شروع سفر فراخوانی می‌شود.
    قفل Route مانع خواندن هندسه/ایستگاه‌ها در میانه ویرایش هم‌زمان می‌شود.
    """
    if trip.route_snapshot is not None:
        return trip.route_snapshot

    service = (
        db.query(Service)
        .filter(Service.id == trip.service_id)
        .first()
    )

    if service is None:
        return None

    snapshot = get_current_route_snapshot(
        db,
        route_id=service.route_id,
        lock_route=True,
    )

    if snapshot is None:
        return None

    trip.route_snapshot = snapshot
    trip.route_snapshot_created_at = datetime.now(timezone.utc)

    return snapshot


def get_trip_route_snapshot(
    db: Session,
    *,
    trip: Trip,
) -> tuple[dict | None, bool]:
    """
    برای سفر شروع‌نشده آخرین نسخه مسیر سرویس را برمی‌گرداند؛
    برای سفر شروع‌شده فقط snapshot ثابت خود Trip را برمی‌گرداند.
    """
    if trip.route_snapshot is not None:
        return trip.route_snapshot, True

    service = (
        db.query(Service)
        .filter(Service.id == trip.service_id)
        .first()
    )

    if service is None:
        return None, False

    return (
        get_current_route_snapshot(
            db,
            route_id=service.route_id,
        ),
        False,
    )


def get_effective_stations(db: Session, trip: Trip):
    """Use the trip's frozen stops whenever a snapshot exists."""
    from types import SimpleNamespace
    snapshot, _ = get_trip_route_snapshot(db, trip=trip)
    if not snapshot:
        return []
    rows = []
    for item in snapshot.get("stations", []):
        if item.get("latitude") is None or item.get("longitude") is None:
            continue
        station = SimpleNamespace(id=item["station_id"], name=item.get("name"),
            latitude=item["latitude"], longitude=item["longitude"], address=item.get("address"))
        stop = SimpleNamespace(id=item.get("route_station_id"), station_id=station.id,
            stop_order=item["stop_order"], estimated_minutes_from_start=item.get("estimated_minutes_from_start"),
            stop_duration_seconds=item.get("stop_duration_seconds"))
        rows.append((stop, station))
    return sorted(rows, key=lambda row: row[0].stop_order)

def validate_trip_route_design(db: Session, trip: Trip):
    from fastapi import HTTPException
    from app.services.route_geometry import route_segments, station_positions
    snapshot, _ = get_trip_route_snapshot(db, trip=trip)
    geometry = (snapshot or {}).get("geometry") or {}
    stops = get_effective_stations(db, trip)
    segments = route_segments(geometry)
    ids = [station.id for _, station in stops]
    positions = station_positions(segments, [station for _, station in stops])
    if (not segments or len(stops) < 2 or any(p is None or p[0] > 100 for p in positions)
            or (geometry.get("station_ids") is not None and geometry["station_ids"] != ids)):
        raise HTTPException(status_code=400, detail="مسیر سفر کامل نیست یا ایستگاه‌ها تغییر کرده‌اند. مسیر را در نقشه طراحی و ذخیره کنید.")
