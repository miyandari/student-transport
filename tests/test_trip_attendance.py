from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.trip_attendance_service import record_sample


class FakeDb:
    def __init__(self, location):
        self.location = location

    def query(self, *args):
        return self

    def filter(self, *args):
        return self

    def order_by(self, *args):
        return self

    def first(self):
        return self.location

    def commit(self):
        pass


def test_proximity_requires_distinct_moving_route_fixes():
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    attendance = SimpleNamespace(trip_id=1, consent=True, status="observing", sample_count=0,
                                 first_match_at=None, last_match_at=None,
                                 last_vehicle_location_id=None, last_distance_meters=None)
    trip = SimpleNamespace(route_snapshot={"geometry": {"type": "LineString",
                             "coordinates": [[51.4, 35.7], [51.5, 35.7]]}})
    db = FakeDb(None)
    for i in range(3):
        stamp = now + timedelta(seconds=i * 20)
        db.location = SimpleNamespace(id=i + 1, recorded_at=stamp, latitude=35.7,
                                      longitude=51.41 + i * 0.001, speed=20)
        record_sample(db, attendance, trip, 35.7, db.location.longitude, 10, now=stamp)
        if i == 0:
            record_sample(db, attendance, trip, 35.7, db.location.longitude, 10, now=stamp)
            assert attendance.sample_count == 1
    assert attendance.status == "likely_present"


def test_stale_vehicle_fix_does_not_confirm_presence():
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    attendance = SimpleNamespace(trip_id=1, consent=True, status="observing", sample_count=2,
                                 first_match_at=now, last_match_at=now,
                                 last_vehicle_location_id=1, last_distance_meters=None)
    db = FakeDb(SimpleNamespace(recorded_at=now - timedelta(seconds=60)))
    record_sample(db, attendance, SimpleNamespace(route_snapshot=None), 35.7, 51.4, 10, now=now)
    assert attendance.status == "observing"
    assert attendance.sample_count == 0
