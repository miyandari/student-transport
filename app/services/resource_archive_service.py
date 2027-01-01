"""Archive network resources while retaining all historical references."""
from datetime import datetime, timezone
from fastapi import HTTPException
from app.models.service import Service
from app.models.route import Route
from app.models.station import Station
from app.models.route_station import RouteStation
from app.models.trip import Trip
from app.models.reservation import Reservation


def require_not_archived(item):
    if item.deleted_at is not None:
        raise HTTPException(status_code=409, detail="این مورد بایگانی شده و قابل ویرایش نیست")


def archive_resource(db, item):
    # Serialize repeated archive requests for the same row.
    db.refresh(item, with_for_update=True)
    if item.deleted_at is not None:
        return item
    if isinstance(item, Service):
        active_reservation = (db.query(Reservation.id).join(Trip, Trip.id == Reservation.trip_id)
            .filter(Trip.service_id == item.id, Trip.status.in_(["scheduled", "boarding", "in_progress"]),
                    Reservation.status == "active").first())
        live = db.query(Trip.id).filter(Trip.service_id == item.id,
                                        Trip.status.in_(["boarding", "in_progress"])).first()
        if active_reservation or live:
            raise HTTPException(status_code=409, detail="سرویس رزرو فعال یا سفر در حال اجرا دارد")
        # Retain future trips as cancelled records; close any waiting requests.
        from app.services.trip_route_snapshot_service import create_trip_route_snapshot
        from app.services.trip_lifecycle_service import cancel_trip_dependents
        pending = db.query(Trip).filter(Trip.service_id == item.id, Trip.status == "scheduled").all()
        for trip in pending:
            create_trip_route_snapshot(db, trip=trip)
            trip.status = "cancelled"
            cancel_trip_dependents(db, trip=trip)
    elif isinstance(item, Route):
        linked = db.query(Service.id).filter(Service.route_id == item.id, Service.is_active.is_(True)).first()
        live = (db.query(Trip.id).join(Service, Trip.service_id == Service.id)
                .filter(Service.route_id == item.id, Trip.status.in_(["scheduled", "boarding", "in_progress"])).first())
        if linked or live:
            raise HTTPException(status_code=409, detail="ابتدا سرویس‌های فعال و سفرهای باز این مسیر را تعیین تکلیف کنید")
    elif isinstance(item, Station):
        linked = (db.query(Route.id).join(RouteStation, RouteStation.route_id == Route.id)
                  .filter(RouteStation.station_id == item.id, Route.is_active.is_(True)).first())
        live = (db.query(Trip.id).join(Service, Trip.service_id == Service.id)
                .join(RouteStation, RouteStation.route_id == Service.route_id)
                .filter(RouteStation.station_id == item.id, Trip.status.in_(["scheduled", "boarding", "in_progress"])).first())
        if linked or live:
            raise HTTPException(status_code=409, detail="ابتدا ایستگاه را از مسیرهای فعال جدا و سفرهای باز را تعیین تکلیف کنید")
    item.is_active = False
    item.deleted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item

def freeze_route_history(db, route_id):
    """Capture legacy completed trips before changing their shared route."""
    from app.services.trip_route_snapshot_service import get_current_route_snapshot
    trips = (db.query(Trip).join(Service, Trip.service_id == Service.id)
             .filter(Service.route_id == route_id, Trip.status.in_(["completed", "cancelled"]),
                     Trip.route_snapshot.is_(None)).all())
    if not trips:
        return
    snapshot = get_current_route_snapshot(db, route_id=route_id)
    if snapshot:
        for trip in trips:
            trip.route_snapshot = snapshot
            trip.route_snapshot_created_at = datetime.now(timezone.utc)


def freeze_station_history(db, station_id):
    ids = db.query(RouteStation.route_id).filter(RouteStation.station_id == station_id).distinct().all()
    for (route_id,) in ids:
        freeze_route_history(db, route_id)
