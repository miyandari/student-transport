"""Monitor sustained deviations using timestamped GPS fixes and the frozen route."""
from datetime import datetime, timezone

from app.core.roles import Roles
from app.models.trip import Trip
from app.models.user import User
from app.services.notification_service import create_notification
from app.services.route_geometry import project, route_segments
from app.services.trip_route_snapshot_service import get_trip_route_snapshot


def update_route_monitor(db, trip, location):
    if trip.status != "in_progress":
        return None
    snapshot, _ = get_trip_route_snapshot(db, trip=trip)
    segments = route_segments((snapshot or {}).get("geometry"))
    if not segments:
        return None
    # Serialize updates for a trip across concurrent location uploads.
    trip = db.query(Trip).filter(Trip.id == trip.id).with_for_update().populate_existing().first()
    state = dict(trip.route_monitor_state or {})
    stamp = location.recorded_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    last = state.get("recorded_at")
    if (now - stamp).total_seconds() > 120 or (last and stamp <= datetime.fromisoformat(last)):
        return None
    match = project(segments, location.latitude, location.longitude)
    if not match:
        return None
    distance = match[0]
    state.update(recorded_at=stamp.isoformat(), distance_meters=round(distance, 1))
    off = bool(state.get("off_route"))
    event = None
    if distance > 80:
        if not state.get("outside_since"):
            state["outside_since"] = stamp.isoformat()
            state["outside_count"] = 0
        state["outside_count"] = state.get("outside_count", 0) + 1
        state["inside_count"] = 0
        elapsed = (stamp - datetime.fromisoformat(state["outside_since"])).total_seconds()
        if not off and state["outside_count"] >= 3 and elapsed >= 30:
            state["off_route"] = True
            event = "route_deviation"
    elif distance <= 40:
        state["outside_since"] = None
        state["outside_count"] = 0
        state["inside_count"] = state.get("inside_count", 0) + 1
        if off and state["inside_count"] >= 2:
            state["off_route"] = False
            event = "route_returned"
    else:
        state["outside_since"] = None
        state["outside_count"] = 0
        state["inside_count"] = 0
    trip.route_monitor_state = state
    if event:
        users = db.query(User).filter(User.is_active.is_(True)).all()
        for user in users:
            driver = user.driver_id is not None and user.driver_id == trip.driver_id
            manager = user.role == Roles.SUPER_ADMIN or (
                user.university_id == trip.university_id and
                user.role in {Roles.UNIVERSITY_ADMIN, Roles.TRANSPORT_MANAGER})
            if driver or manager:
                create_notification(db, user_id=user.id, university_id=trip.university_id,
                    notification_type=event, title="انحراف از مسیر" if event == "route_deviation" else "بازگشت به مسیر",
                    message=f"سفر {trip.id}، فاصله از مسیر {round(distance)} متر",
                    data={"trip_id": trip.id, "distance_meters": round(distance, 1)})
    db.commit()
    return event
