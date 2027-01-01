"""Opt-in proximity evidence. Evidence is not proof of boarding."""
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt

from fastapi import HTTPException
from app.models.trip_attendance import TripAttendance
from app.models.vehicle_location import VehicleLocation


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def distance_meters(lat1, lon1, lat2, lon2):
    a = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    return 12742000 * asin(min(1, sqrt(a)))


def record_sample(db, attendance, trip, latitude, longitude, accuracy, now=None):
    now = now or datetime.now(timezone.utc)
    if not attendance.consent or attendance.status not in {"observing", "likely_present"}:
        raise HTTPException(status_code=400, detail="بررسی خودکار فعال نیست")
    location = (db.query(VehicleLocation).filter(VehicleLocation.trip_id == attendance.trip_id)
                .order_by(VehicleLocation.recorded_at.desc(), VehicleLocation.id.desc()).first())
    if attendance.status == "likely_present":
        return attendance
    if not location or not 0 <= (now - utc(location.recorded_at)).total_seconds() <= 45:
        attendance.sample_count = 0
        attendance.first_match_at = attendance.last_match_at = None
        attendance.last_distance_meters = None
        db.commit()
        return attendance
    from app.services.route_geometry import project, route_segments
    segments = route_segments((trip.route_snapshot or {}).get("geometry"))
    route_match = project(segments, location.latitude, location.longitude)
    distance = distance_meters(latitude, longitude, location.latitude, location.longitude)
    attendance.last_distance_meters = round(distance, 1)
    if (accuracy > 50 or distance > 50 or location.speed is None or location.speed < 5
            or route_match is None or route_match[0] > 80):
        attendance.sample_count = 0
        attendance.first_match_at = attendance.last_match_at = None
    elif location.id != attendance.last_vehicle_location_id:
        stamp = utc(location.recorded_at)
        if attendance.last_match_at and (stamp - utc(attendance.last_match_at)).total_seconds() > 90:
            attendance.sample_count = 0
            attendance.first_match_at = None
        if not attendance.last_match_at or (stamp - utc(attendance.last_match_at)).total_seconds() >= 15:
            attendance.sample_count += 1
            attendance.first_match_at = attendance.first_match_at or stamp
            attendance.last_match_at = stamp
            attendance.last_vehicle_location_id = location.id
            if attendance.sample_count >= 3 and (stamp - utc(attendance.first_match_at)).total_seconds() >= 40:
                attendance.status = "likely_present"
    db.commit()
    return attendance


def attendance_response(item):
    return {"status": item.status, "consent": item.consent, "sample_count": item.sample_count}
