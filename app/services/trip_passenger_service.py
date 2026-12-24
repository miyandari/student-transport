from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.reservation import Reservation
from app.models.trip_passenger import TripPassenger
from app.models.trip import Trip
from app.models.student import Student
from app.models.station import Station
from app.models.route_station import RouteStation


ACTIVE_TRIP_STATUSES = {
    "boarding",
    "in_progress",
}

ALLOWED_GENDER_RESTRICTIONS = {
    "mixed",
    "male",
    "female",
}


def get_trip(
    db: Session,
    trip_id: int,
    *,
    for_update: bool = False,
) -> Trip:
    query = (
        db.query(Trip)
        .filter(
            Trip.id == trip_id,
            Trip.is_active.is_(True),
        )
    )

    if for_update:
        query = query.with_for_update()

    trip = query.first()

    if trip is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="سفر موردنظر پیدا نشد",
        )

    return trip


def validate_trip_for_boarding(
    trip: Trip,
) -> None:
    if trip.status not in ACTIVE_TRIP_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="در وضعیت فعلی سفر، امکان ثبت سوارشدن مسافر وجود ندارد",
        )


def get_student(
    db: Session,
    student_id: int,
) -> Student:
    student = (
        db.query(Student)
        .filter(
            Student.id == student_id,
            Student.is_active.is_(True),
        )
        .first()
    )

    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="دانشجوی موردنظر پیدا نشد یا غیرفعال است",
        )

    return student


def validate_student_access(
    student: Student,
    trip: Trip,
) -> None:
    if student.university_id != trip.university_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="دانشجو متعلق به دانشگاه این سفر نیست",
        )


def validate_gender_restriction(
    student: Student,
    trip: Trip,
) -> None:
    if trip.service is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="سرویس مربوط به این سفر معتبر نیست",
        )

    restriction = (
        trip.service.gender_restriction or "mixed"
    ).strip().lower()

    if restriction not in ALLOWED_GENDER_RESTRICTIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="محدودیت جنسیتی سرویس نامعتبر است",
        )

    if restriction == "mixed":
        return

    if student.gender != restriction:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="این سرویس برای جنسیت دانشجوی انتخاب‌شده مجاز نیست",
        )


def get_active_passenger(
    db: Session,
    trip_id: int,
    student_id: int,
) -> TripPassenger | None:
    return (
        db.query(TripPassenger)
        .filter(
            TripPassenger.trip_id == trip_id,
            TripPassenger.student_id == student_id,
            TripPassenger.boarding_time.is_not(None),
            TripPassenger.alighting_time.is_(None),
        )
        .first()
    )


def validate_duplicate_boarding(
    db: Session,
    trip_id: int,
    student_id: int,
) -> None:
    active_passenger = get_active_passenger(
        db=db,
        trip_id=trip_id,
        student_id=student_id,
    )

    if active_passenger is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="این دانشجو در این سفر قبلاً سوار شده است",
        )


def validate_station_for_trip(
    db: Session,
    trip: Trip,
    station_id: int,
    field_name: str,
) -> Station:
    station = (
        db.query(Station)
        .filter(
            Station.id == station_id,
            Station.is_active.is_(True),
        )
        .first()
    )

    if station is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{field_name} موردنظر پیدا نشد یا غیرفعال است",
        )

    if station.university_id != trip.university_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{field_name} متعلق به دانشگاه این سفر نیست",
        )

    if trip.service is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="سرویس مربوط به این سفر معتبر نیست",
        )

    route = trip.service.route

    if route is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="مسیر مربوط به این سرویس معتبر نیست",
        )

    if route.university_id != trip.university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="مسیر سرویس متعلق به این دانشگاه نیست",
        )

    route_station = (
        db.query(RouteStation)
        .filter(
            RouteStation.route_id == route.id,
            RouteStation.station_id == station.id,
        )
        .first()
    )

    if route_station is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} در مسیر این سفر قرار ندارد",
        )

    return station


def count_onboard_seated_passengers(
    db: Session,
    trip_id: int,
) -> int:
    return (
        db.query(TripPassenger)
        .filter(
            TripPassenger.trip_id == trip_id,
            TripPassenger.boarding_time.is_not(None),
            TripPassenger.alighting_time.is_(None),
            TripPassenger.is_standing.is_(False),
        )
        .count()
    )


def count_onboard_standing_passengers(
    db: Session,
    trip_id: int,
) -> int:
    return (
        db.query(TripPassenger)
        .filter(
            TripPassenger.trip_id == trip_id,
            TripPassenger.boarding_time.is_not(None),
            TripPassenger.alighting_time.is_(None),
            TripPassenger.is_standing.is_(True),
        )
        .count()
    )


def has_active_reservation(
    db: Session,
    trip_id: int,
    student_id: int,
) -> bool:
    return (
        db.query(Reservation.id)
        .filter(
            Reservation.trip_id == trip_id,
            Reservation.student_id == student_id,
            Reservation.status == "active",
        )
        .first()
        is not None
    )


def count_seats_committed(
    db: Session,
    trip_id: int,
) -> int:
    """
    صندلی‌های اشغال یا تعهدشده: رزروهای فعال + مسافران نشسته‌ی سوارشده‌ای
    که رزرو فعال ندارند (تا مسافر بدون رزرو صندلی رزروشده‌ی دیگری را نگیرد).
    """
    reserved = (
        db.query(Reservation)
        .filter(
            Reservation.trip_id == trip_id,
            Reservation.status == "active",
        )
        .count()
    )

    reserved_students = (
        db.query(Reservation.student_id)
        .filter(
            Reservation.trip_id == trip_id,
            Reservation.status == "active",
        )
    )

    walk_in_seated = (
        db.query(TripPassenger)
        .filter(
            TripPassenger.trip_id == trip_id,
            TripPassenger.boarding_time.is_not(None),
            TripPassenger.alighting_time.is_(None),
            TripPassenger.is_standing.is_(False),
            TripPassenger.student_id.notin_(reserved_students),
        )
        .count()
    )

    return reserved + walk_in_seated


def _route_station_orders(db: Session, trip: Trip) -> dict[int, int]:
    """ترتیب ایستگاه‌های مسیر سفر را برمی‌گرداند."""
    if trip.service is None or trip.service.route_id is None:
        return {}
    rows = (
        db.query(RouteStation.station_id, RouteStation.stop_order)
        .filter(RouteStation.route_id == trip.service.route_id)
        .order_by(RouteStation.stop_order.asc())
        .all()
    )
    return {station_id: order for station_id, order in rows}


def _station_interval(
    orders: dict[int, int],
    boarding_station_id: int | None,
    alighting_station_id: int | None,
) -> tuple[int, int] | None:
    if len(orders) < 2:
        return None
    first = min(orders.values())
    last = max(orders.values())
    # ایستگاه قدیمی/ناموجود را محافظه‌کارانه کل مسیر فرض می‌کنیم تا
    # اطلاعات ناقص باعث آزاد نشان‌دادن ظرفیت واقعی نشود.
    start = (
        orders.get(boarding_station_id, first)
        if boarding_station_id is not None
        else first
    )
    end = (
        orders.get(alighting_station_id, last)
        if alighting_station_id is not None
        else last
    )
    if start >= end:
        return None
    return start, end


def _max_segment_occupancy(
    intervals: list[tuple[int, int]],
    candidate: tuple[int, int],
) -> int:
    start, end = candidate
    return max(
        (
            sum(1 for a, b in intervals if a <= segment and b > segment)
            for segment in range(start, end)
        ),
        default=0,
    )


def get_segment_occupancy(
    db: Session,
    trip: Trip,
    *,
    is_standing: bool,
    boarding_station_id: int | None,
    alighting_station_id: int | None,
) -> int | None:
    """بیشترین اشغال فعلی در قطعاتی که مسافر جدید طی می‌کند؛ None یعنی مسیر قابل محاسبه نیست."""
    orders = _route_station_orders(db, trip)
    candidate = _station_interval(orders, boarding_station_id, alighting_station_id)
    if candidate is None:
        return None

    trip_passengers = (
        db.query(TripPassenger)
        .filter(
            TripPassenger.trip_id == trip.id,
            TripPassenger.boarding_time.is_not(None),
        )
        .all()
    )
    # رزرو دانشجویی که قبلاً سوار شده (حتی اگر بعداً پیاده شده باشد)
    # نباید دوباره به‌عنوان تعهد رزرو شمرده شود.
    boarded_ids = {p.student_id for p in trip_passengers}
    active_passengers = [
        p for p in trip_passengers
        if p.alighting_time is None and p.is_standing is is_standing
    ]

    intervals: list[tuple[int, int]] = []

    # رزرو فعال تا مقصد نهایی تعهد ظرفیت محسوب می‌شود؛ اگر دانشجو سوار شده،
    # بازه واقعی TripPassenger جای رزرو را می‌گیرد تا دوباره‌شماری نشود.
    reservations = (
        db.query(Reservation)
        .filter(
            Reservation.trip_id == trip.id,
            Reservation.status == "active",
            Reservation.is_standing.is_(is_standing),
        )
        .all()
    )
    for reservation in reservations:
        if reservation.student_id in boarded_ids:
            continue
        interval = _station_interval(orders, reservation.station_id, None)
        if interval is not None:
            intervals.append(interval)

    for passenger in active_passengers:
        interval = _station_interval(
            orders,
            passenger.boarding_station_id,
            passenger.alighting_station_id,
        )
        if interval is not None:
            intervals.append(interval)

    return _max_segment_occupancy(intervals, candidate)


def get_available_boarding_mode(
    db: Session,
    trip: Trip,
    requested_is_standing: bool,
    *,
    boarding_station_id: int | None = None,
    alighting_station_id: int | None = None,
) -> bool | None:
    orders = _route_station_orders(db, trip)
    candidate = _station_interval(orders, boarding_station_id, alighting_station_id)

    # اگر مسیر یا ایستگاه‌های قدیمی اطلاعات کافی ندارند، رفتار محافظه‌کارانه‌ی
    # قبلی حفظ می‌شود و کل ظرفیت سفر مبنا قرار می‌گیرد.
    if candidate is None:
        seated_count = count_seats_committed(db, trip.id)
        standing_count = count_onboard_standing_passengers(db, trip.id)
    else:
        seated_count = get_segment_occupancy(
            db, trip, is_standing=False,
            boarding_station_id=boarding_station_id,
            alighting_station_id=alighting_station_id,
        ) or 0
        standing_count = get_segment_occupancy(
            db, trip, is_standing=True,
            boarding_station_id=boarding_station_id,
            alighting_station_id=alighting_station_id,
        ) or 0

    seated_capacity = trip.seated_capacity or 0
    standing_capacity = trip.standing_capacity or 0

    if requested_is_standing:
        return True if trip.allow_standing and standing_count < standing_capacity else None
    if seated_count < seated_capacity:
        return False
    if trip.allow_standing and standing_count < standing_capacity:
        return True
    return None

def validate_passenger_capacity(
    db: Session,
    trip: Trip,
    is_standing: bool,
    student_id: int | None = None,
    boarding_station_id: int | None = None,
    alighting_station_id: int | None = None,
) -> None:
    if is_standing:
        if not trip.allow_standing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ایستادن در این سفر مجاز نیست",
            )

        current_standing = get_segment_occupancy(
            db,
            trip,
            is_standing=True,
            boarding_station_id=boarding_station_id,
            alighting_station_id=alighting_station_id,
        )
        if current_standing is None:
            current_standing = count_onboard_standing_passengers(
                db=db,
                trip_id=trip.id,
            )

        if (
            trip.standing_capacity is not None
            and current_standing >= trip.standing_capacity
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="ظرفیت مسافران ایستاده تکمیل شده است",
            )

        return

    # دانشجوی دارای رزرو فعال، صندلی‌اش از قبل تضمین شده است
    if student_id is not None and has_active_reservation(
        db,
        trip.id,
        student_id,
    ):
        return

    current_seated = get_segment_occupancy(
        db,
        trip,
        is_standing=False,
        boarding_station_id=boarding_station_id,
        alighting_station_id=alighting_station_id,
    )
    if current_seated is None:
        current_seated = count_seats_committed(db=db, trip_id=trip.id)

    if trip.seated_capacity is not None and current_seated >= trip.seated_capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ظرفیت صندلی در بخشی از مسیر انتخاب‌شده تکمیل است",
        )


def insert_passenger(
    db: Session,
    passenger: TripPassenger,
) -> None:
    """
    درج مسافر در یک SAVEPOINT.

    اگر دو درخواست همزمان برای یک دانشجو برسند، قید یکتای دیتابیس
    یکی را رد می‌کند؛ به‌جای خطای ۵۰۰ پیام روشن ۴۰۹ برمی‌گردد و
    بقیه‌ی تراکنش (مثلاً درخواست سوارشدن) سالم می‌ماند.
    """
    try:
        with db.begin_nested():
            db.add(passenger)
            db.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="دانشجو قبلاً در این سفر سوار شده است",
        )


def _finish(db: Session, passenger: TripPassenger, commit: bool) -> TripPassenger:
    if commit:
        db.commit()
        db.refresh(passenger)
    else:
        db.flush()
    return passenger


def create_trip_passenger(
    db: Session,
    *,
    trip_id: int,
    student_id: int,
    boarding_method: str,
    is_standing: bool,
    boarding_station_id: int | None,
    alighting_station_id: int | None,
    commit: bool = True,
) -> TripPassenger:

    trip = get_trip(
        db,
        trip_id,
        for_update=True,
    )

    validate_trip_for_boarding(trip)

    student = get_student(
        db,
        student_id,
    )

    validate_student_access(
        student,
        trip,
    )

    validate_gender_restriction(
        student,
        trip,
    )

    validate_duplicate_boarding(
        db,
        trip.id,
        student.id,
    )

    if boarding_station_id is not None:
        validate_station_for_trip(
            db,
            trip,
            boarding_station_id,
            "ایستگاه سوارشدن",
        )

    if alighting_station_id is not None:
        validate_station_for_trip(
            db,
            trip,
            alighting_station_id,
            "ایستگاه پیاده‌شدن",
        )

    # دانشجوی دارای رزرو فعال همیشه روی صندلی می‌نشیند
    if has_active_reservation(db, trip.id, student.id):
        is_standing = False

    validate_passenger_capacity(
        db,
        trip,
        is_standing,
        student.id,
        boarding_station_id,
        alighting_station_id,
    )

    passenger = TripPassenger(
        trip_id=trip.id,
        student_id=student.id,
        boarding_time=datetime.now(timezone.utc),
        boarding_station_id=boarding_station_id,
        boarding_method=boarding_method,
        is_standing=is_standing,
        alighting_station_id=alighting_station_id,
    )

    insert_passenger(db, passenger)

    return _finish(db, passenger, commit)


def board_passenger(
    db: Session,
    *,
    trip_id: int,
    student_id: int,
    boarding_method: str,
    is_standing: bool,
    boarding_station_id: int | None,
    alighting_station_id: int | None = None,
    commit: bool = True,
) -> TripPassenger:

    trip = get_trip(
        db,
        trip_id,
        for_update=True,
    )

    validate_trip_for_boarding(trip)

    student = get_student(
        db,
        student_id,
    )

    validate_student_access(
        student,
        trip,
    )

    validate_gender_restriction(
        student,
        trip,
    )

    validate_duplicate_boarding(
        db,
        trip.id,
        student.id,
    )

    if boarding_station_id is not None:
        validate_station_for_trip(
            db,
            trip,
            boarding_station_id,
            "ایستگاه سوارشدن",
        )

    if alighting_station_id is not None:
        validate_station_for_trip(
            db,
            trip,
            alighting_station_id,
            "ایستگاه پیاده‌شدن",
        )

    # دانشجوی دارای رزرو فعال همیشه روی صندلی می‌نشیند
    if has_active_reservation(db, trip.id, student.id):
        is_standing = False

    validate_passenger_capacity(
        db,
        trip,
        is_standing,
        student.id,
        boarding_station_id,
        alighting_station_id,
    )

    passenger = TripPassenger(
        trip_id=trip.id,
        student_id=student.id,
        boarding_time=datetime.now(timezone.utc),
        boarding_station_id=boarding_station_id,
        alighting_station_id=alighting_station_id,
        boarding_method=boarding_method,
        is_standing=is_standing,
    )

    insert_passenger(db, passenger)

    return _finish(db, passenger, commit)


def validate_waitlist_capacity(
    db: Session,
    trip: Trip,
    is_standing: bool,
) -> bool:
    return (
        get_available_boarding_mode(
            db,
            trip,
            is_standing,
        )
        is not None
    )


def create_waitlist_promotion_notification(
    db: Session,
    *,
    student_id: int,
    trip: Trip,
    request,
    passenger: TripPassenger,
) -> None:
    from app.models.user import User
    from app.services.notification_service import create_notification

    user = (
        db.query(User)
        .filter(
            User.student_id == student_id,
            User.is_active.is_(True),
        )
        .first()
    )

    if user is None:
        return

    create_notification(
        db,
        user_id=user.id,
        university_id=trip.university_id,
        notification_type="boarding_request_waitlist_promoted",
        title="درخواست صف انتظار تأیید شد",
        message=(
            "با آزادشدن ظرفیت، درخواست شما به‌صورت خودکار "
            "تأیید و سوارشدن ثبت شد."
        ),
        data={
            "boarding_request_id": request.id,
            "trip_id": trip.id,
            "trip_passenger_id": passenger.id,
            "boarding_method": "automatic_waitlist",
            "is_standing": passenger.is_standing,
        },
    )


def promote_waitlisted_boarding_requests(
    db: Session,
    *,
    trip_id: int,
) -> list[TripPassenger]:
    from app.models.boarding_request import BoardingRequest

    trip = get_trip(
        db,
        trip_id,
        for_update=True,
    )

    validate_trip_for_boarding(trip)

    requests = (
        db.query(BoardingRequest)
        .filter(
            BoardingRequest.trip_id == trip.id,
            BoardingRequest.status == "pending",
            BoardingRequest.requires_driver_approval.is_(False),
        )
        .order_by(
            BoardingRequest.requested_at.asc(),
            BoardingRequest.id.asc(),
        )
        .all()
    )

    promoted_passengers: list[TripPassenger] = []

    for request in requests:
        student = get_student(
            db,
            request.student_id,
        )

        validate_student_access(
            student,
            trip,
        )

        validate_gender_restriction(
            student,
            trip,
        )

        if get_active_passenger(
            db,
            trip.id,
            student.id,
        ) is not None:
            request.status = "cancelled"
            request.responded_at = datetime.now(timezone.utc)
            continue

        actual_is_standing = get_available_boarding_mode(
            db,
            trip,
            request.is_standing,
        )

        if actual_is_standing is None:
            break

        passenger = TripPassenger(
            trip_id=trip.id,
            student_id=student.id,
            boarding_time=datetime.now(timezone.utc),
            boarding_station_id=request.boarding_station_id,
            boarding_method="automatic_waitlist",
            is_standing=actual_is_standing,
        )

        db.add(passenger)
        db.flush()

        request.status = "approved"
        request.responded_at = datetime.now(timezone.utc)
        request.responded_by_user_id = None
        request.rejection_reason = None
        request.is_standing = actual_is_standing

        create_waitlist_promotion_notification(
            db,
            student_id=student.id,
            trip=trip,
            request=request,
            passenger=passenger,
        )

        promoted_passengers.append(passenger)

    db.commit()

    for passenger in promoted_passengers:
        db.refresh(passenger)

    return promoted_passengers


def alight_passenger(
    db: Session,
    *,
    passenger_id: int,
    alighting_station_id: int | None,
) -> TripPassenger:

    passenger = (
        db.query(TripPassenger)
        .filter(
            TripPassenger.id == passenger_id,
        )
        .first()
    )

    if passenger is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="رکورد مسافر پیدا نشد",
        )

    if passenger.boarding_time is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="برای این مسافر زمان سوارشدن ثبت نشده است",
        )

    if passenger.alighting_time is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="پیاده‌شدن این مسافر قبلاً ثبت شده است",
        )

    trip = get_trip(
        db,
        passenger.trip_id,
    )

    if alighting_station_id is not None:
        validate_station_for_trip(
            db,
            trip,
            alighting_station_id,
            "ایستگاه پیاده‌شدن",
        )

    passenger.alighting_time = datetime.now(timezone.utc)
    passenger.alighting_station_id = alighting_station_id

    db.commit()

    promote_waitlisted_boarding_requests(
        db,
        trip_id=passenger.trip_id,
    )

    db.refresh(passenger)

    return passenger