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
    stations = []

    for route_station in sorted(
        route_stations,
        key=lambda item: item.stop_order,
    ):
        station = route_station.station
        if station is None:
            continue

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
