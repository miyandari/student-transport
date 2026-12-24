from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
import app.models
from app.models.route import Route
from app.models.route_station import RouteStation
from app.models.station import Station
from app.models.service import Service
from app.models.trip import Trip
from app.models.university import University
from app.models.student import Student
from app.models.reservation import Reservation
from app.models.trip_passenger import TripPassenger
from app.services.trip_passenger_service import (
    _max_segment_occupancy,
    _station_interval,
    get_available_boarding_mode,
    get_segment_occupancy,
)


def test_interval_defaults_to_full_route_when_station_unspecified():
    orders = {10: 1, 20: 2, 30: 3, 40: 4}
    assert _station_interval(orders, None, None) == (1, 4)
    assert _station_interval(orders, 20, None) == (2, 4)


def test_reverse_or_same_station_interval_is_invalid():
    orders = {10: 1, 20: 2, 30: 3}
    assert _station_interval(orders, 20, 20) is None
    assert _station_interval(orders, 30, 10) is None


def test_capacity_counts_only_overlapping_segments():
    intervals = [(1, 3), (3, 5), (5, 6)]
    assert _max_segment_occupancy(intervals, (2, 4)) == 1


def test_capacity_ignores_disjoint_segments():
    intervals = [(1, 2), (4, 6)]
    assert _max_segment_occupancy(intervals, (2, 4)) == 0


def test_capacity_uses_peak_load_not_total_trip_count():
    intervals = [(1, 4), (1, 2), (2, 4)]
    assert _max_segment_occupancy(intervals, (1, 4)) == 2


def test_database_segment_capacity_uses_boarding_and_dropoff_stops():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        university = University(name="Test University", code="TEST")
        db.add(university)
        db.flush()

        route = Route(
            university_id=university.id,
            name="Test Route",
            code="R-TEST",
            direction="outbound",
            is_active=True,
        )
        db.add(route)
        db.flush()

        stations = []
        for index in range(4):
            station = Station(
                university_id=university.id,
                name=f"Station {index + 1}",
                is_active=True,
            )
            db.add(station)
            db.flush()
            stations.append(station)
            db.add(
                RouteStation(
                    route_id=route.id,
                    station_id=station.id,
                    stop_order=index + 1,
                )
            )

        service = Service(
            university_id=university.id,
            route_id=route.id,
            name="Test Service",
            code="S-TEST",
            service_type="regular",
            gender_restriction="mixed",
            is_active=True,
        )
        db.add(service)
        db.flush()

        trip = Trip(
            university_id=university.id,
            service_id=service.id,
            trip_date=date.today(),
            planned_departure_time=datetime.now(timezone.utc),
            status="boarding",
            is_active=True,
            seated_capacity=2,
            standing_capacity=0,
            allow_standing=False,
        )
        db.add(trip)
        db.flush()

        students = []
        for index in range(2):
            student = Student(
                university_id=university.id,
                student_number=f"ST-{index}",
                first_name="Test",
                last_name=f"Student {index}",
                gender="male",
                is_active=True,
            )
            db.add(student)
            db.flush()
            students.append(student)

        db.add_all([
            Reservation(
                trip_id=trip.id,
                student_id=students[0].id,
                station_id=stations[0].id,
                reservation_time=datetime.now(timezone.utc),
                status="active",
                is_standing=False,
            ),
            Reservation(
                trip_id=trip.id,
                student_id=students[1].id,
                station_id=stations[2].id,
                reservation_time=datetime.now(timezone.utc),
                status="active",
                is_standing=False,
            ),
        ])
        db.commit()

        assert get_segment_occupancy(
            db, trip, is_standing=False,
            boarding_station_id=stations[0].id,
            alighting_station_id=stations[1].id,
        ) == 1
        assert get_available_boarding_mode(
            db, trip, False,
            boarding_station_id=stations[0].id,
            alighting_station_id=stations[1].id,
        ) is False
        assert get_available_boarding_mode(
            db, trip, False,
            boarding_station_id=stations[1].id,
            alighting_station_id=stations[3].id,
        ) is None
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
