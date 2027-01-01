from app.models.trip import Trip
from app.schemas.trip import TripResponse


def test_trip_response_includes_assigned_plate(db):
    trip = db.query(Trip).filter(Trip.vehicle_id.isnot(None)).first()
    assert trip is not None
    assert TripResponse.model_validate(trip).vehicle_plate == trip.vehicle.plate_number


def test_trip_response_without_vehicle_has_no_plate(db):
    trip = db.query(Trip).first()
    trip.vehicle_id = None
    db.flush()
    db.expire(trip, ["vehicle"])
    assert TripResponse.model_validate(trip).vehicle_plate is None
    db.rollback()
