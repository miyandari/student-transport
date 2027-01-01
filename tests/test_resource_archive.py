from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.models.service import Service
from app.models.route import Route
from app.models.station import Station
from app.models.route_station import RouteStation
from app.models.reservation import Reservation
from app.models.trip import Trip
from app.services.resource_archive_service import archive_resource


def test_service_with_active_reservation_cannot_be_archived(db, make_trip, students):
    trip = make_trip(status="scheduled")
    reservation = Reservation(trip_id=trip.id, student_id=students[0].id,
                              reservation_time=datetime.now(timezone.utc), status="active")
    db.add(reservation)
    db.commit()
    service = db.get(Service, trip.service_id)
    with pytest.raises(HTTPException) as exc:
        archive_resource(db, service)
    assert exc.value.status_code == 409
    assert service.deleted_at is None


def test_archive_keeps_completed_trip_and_is_idempotent(db):
    source = db.query(Service).first()
    service = Service(university_id=source.university_id, route_id=source.route_id,
                      name="Archived test", code="ARCHIVE-TEST", service_type=source.service_type,
                      gender_restriction=source.gender_restriction, is_active=True)
    db.add(service)
    db.flush()
    trip = Trip(university_id=source.university_id, service_id=service.id,
                trip_date=datetime.now(timezone.utc).date(),
                planned_departure_time=datetime.now(timezone.utc), status="completed", is_active=False)
    scheduled = Trip(university_id=source.university_id, service_id=service.id,
                     trip_date=datetime.now(timezone.utc).date(),
                     planned_departure_time=datetime.now(timezone.utc), status="scheduled", is_active=True)
    db.add_all([trip, scheduled])
    db.commit()
    archive_resource(db, service)
    stamp = service.deleted_at
    assert stamp is not None and not service.is_active
    assert db.get(Trip, trip.id).service_id == service.id
    assert scheduled.status == "cancelled" and scheduled.route_snapshot is not None
    archive_resource(db, service)
    assert service.deleted_at == stamp


def test_linked_route_and_station_cannot_be_archived(db):
    service = db.query(Service).filter(Service.is_active.is_(True)).first()
    route = db.get(Route, service.route_id)
    with pytest.raises(HTTPException) as exc:
        archive_resource(db, route)
    assert exc.value.status_code == 409
    link = (db.query(RouteStation).join(Route, Route.id == RouteStation.route_id)
            .filter(Route.is_active.is_(True)).first())
    station = db.get(Station, link.station_id)
    with pytest.raises(HTTPException) as exc:
        archive_resource(db, station)
    assert exc.value.status_code == 409
