from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db

from app.models.route import Route
from app.models.university import University
from app.models.user import User

from app.schemas.route import (
    RouteCreate,
    RouteResponse,
)

from app.core.dependencies import (
    get_current_user,
    check_university_access,
)

from app.core.roles import Roles


router = APIRouter(
    prefix="/routes",
    tags=["Routes"],
)


# =========================================================
# Helpers
# =========================================================

def normalize_text(
    value: str | None,
):
    if value is None:
        return None

    return value.strip()


def check_management_role(
    current_user: User,
):
    allowed_roles = {
        Roles.SUPER_ADMIN,
        Roles.UNIVERSITY_ADMIN,
        Roles.TRANSPORT_MANAGER,
    }

    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما مجوز مدیریت مسیرها را ندارید",
        )


def check_view_role(
    current_user: User,
):
    allowed_roles = {
        Roles.SUPER_ADMIN,
        Roles.UNIVERSITY_ADMIN,
        Roles.TRANSPORT_MANAGER,
        Roles.DRIVER,
        Roles.STUDENT,
    }

    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما مجوز مشاهده مسیرها را ندارید",
        )


def validate_direction(
    direction: str,
):
    if direction not in {
        "outbound",
        "inbound",
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="جهت مسیر باید outbound یا inbound باشد",
        )


def get_route_or_404(
    db: Session,
    route_id: int,
) -> Route:

    if route_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="شناسه مسیر نامعتبر است",
        )

    route = (
        db.query(Route)
        .filter(Route.id == route_id)
        .first()
    )

    if route is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="مسیر پیدا نشد",
        )

    return route


def validate_university(
    db: Session,
    university_id: int,
):
    university = (
        db.query(University)
        .filter(
            University.id == university_id
        )
        .first()
    )

    if university is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="دانشگاه موردنظر پیدا نشد",
        )

    if not university.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="دانشگاه موردنظر غیرفعال است",
        )

    return university


def validate_route_data(
    db: Session,
    route_data: RouteCreate,
    current_route_id: int | None = None,
):
    name = normalize_text(
        route_data.name
    )

    code = normalize_text(
        route_data.code
    )

    description = normalize_text(
        route_data.description
    )

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="نام مسیر نمی‌تواند خالی باشد",
        )

    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="کد مسیر نمی‌تواند خالی باشد",
        )

    validate_direction(
        route_data.direction
    )

    query = (
        db.query(Route)
        .filter(
            Route.university_id == route_data.university_id,
            Route.code == code,
        )
    )

    if current_route_id is not None:
        query = query.filter(
            Route.id != current_route_id
        )

    existing_route = query.first()

    if existing_route is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="کد این مسیر قبلاً در این دانشگاه ثبت شده است",
        )

    return (
        name,
        code,
        description,
    )


# =========================================================
# Create Route
# =========================================================

@router.post(
    "/",
    response_model=RouteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_route(
    route_data: RouteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    check_management_role(
        current_user
    )

    validate_university(
        db=db,
        university_id=route_data.university_id,
    )

    check_university_access(
        current_user=current_user,
        university_id=route_data.university_id,
    )

    name, code, description = validate_route_data(
        db=db,
        route_data=route_data,
    )

    route = Route(
        university_id=route_data.university_id,
        name=name,
        code=code,
        direction=route_data.direction,
        description=description,
        is_active=route_data.is_active,
    )

    db.add(route)

    try:
        db.commit()
        db.refresh(route)
    except Exception:
        db.rollback()
        raise

    return route


# =========================================================
# Get Routes
# =========================================================

@router.get(
    "/",
    response_model=list[RouteResponse],
)
def get_routes(
    university_id: int | None = None,
    direction: str | None = None,
    is_active: bool | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    check_view_role(
        current_user
    )

    query = db.query(Route)

    # -----------------------------------------------------
    # Super Admin
    # -----------------------------------------------------

    if current_user.role == Roles.SUPER_ADMIN:

        if university_id is not None:
            query = query.filter(
                Route.university_id == university_id
            )

    # -----------------------------------------------------
    # University Users / Driver / Student
    # -----------------------------------------------------

    else:

        if current_user.university_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب کاربری شما به دانشگاهی متصل نیست",
            )

        query = query.filter(
            Route.university_id
            == current_user.university_id
        )

        if university_id is not None:
            if university_id != current_user.university_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="شما به مسیرهای این دانشگاه دسترسی ندارید",
                )

    # -----------------------------------------------------
    # Direction
    # -----------------------------------------------------

    if direction is not None:

        validate_direction(
            direction
        )

        query = query.filter(
            Route.direction == direction
        )

    # -----------------------------------------------------
    # Active Filter
    # -----------------------------------------------------

    if is_active is not None:

        query = query.filter(
            Route.is_active == is_active
        )

    return (
        query
        .order_by(
            Route.id.desc()
        )
        .all()
    )


# =========================================================
# Get Route By ID
# =========================================================

@router.get(
    "/{route_id}",
    response_model=RouteResponse,
)
def get_route(
    route_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    check_view_role(
        current_user
    )

    route = get_route_or_404(
        db=db,
        route_id=route_id,
    )

    check_university_access(
        current_user=current_user,
        university_id=route.university_id,
    )

    return route


# =========================================================
# Update Route
# =========================================================

@router.patch(
    "/{route_id}",
    response_model=RouteResponse,
)
def update_route(
    route_id: int,
    route_data: RouteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    check_management_role(
        current_user
    )

    route = get_route_or_404(
        db=db,
        route_id=route_id,
    )
    from app.services.resource_archive_service import require_not_archived
    require_not_archived(route)

    check_university_access(
        current_user=current_user,
        university_id=route.university_id,
    )

    if (
        route_data.university_id
        != route.university_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="امکان تغییر دانشگاه مسیر از این بخش وجود ندارد",
        )

    name, code, description = validate_route_data(
        db=db,
        route_data=route_data,
        current_route_id=route.id,
    )

    from app.services.resource_archive_service import freeze_route_history
    freeze_route_history(db, route.id)
    route.name = name
    route.code = code
    route.direction = route_data.direction
    route.description = description
    route.is_active = route_data.is_active

    try:
        db.commit()
        db.refresh(route)
    except Exception:
        db.rollback()
        raise

    return route


# =========================================================
# Update Route Status
# =========================================================

@router.patch(
    "/{route_id}/status",
    response_model=RouteResponse,
)
def update_route_status(
    route_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    check_management_role(
        current_user
    )

    route = get_route_or_404(
        db=db,
        route_id=route_id,
    )
    from app.services.resource_archive_service import require_not_archived
    require_not_archived(route)

    check_university_access(
        current_user=current_user,
        university_id=route.university_id,
    )

    route.is_active = is_active

    try:
        db.commit()
        db.refresh(route)
    except Exception:
        db.rollback()
        raise

    return route

class RouteDesignWaypoint(BaseModel):
    segment: int = Field(ge=0)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class RouteStationOverride(BaseModel):
    station_id: int = Field(gt=0)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class BusRoutePoint(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class DirectionRule(BaseModel):
    coordinates: list[tuple[float, float]] = Field(min_length=2, max_length=100)

    @field_validator("coordinates")
    @classmethod
    def valid_coordinates(cls, value):
        if any(not (-180 <= x <= 180 and -90 <= y <= 90) for x, y in value):
            raise ValueError("Invalid coordinates")
        return value


class RouteGeometryUpdate(BaseModel):
    type: str = Field(default="LineString", pattern="^LineString$")
    coordinates: list[list[float]] = Field(min_length=2, max_length=20000)
    direction: str | None = Field(default=None, pattern="^(outbound|inbound)$")
    design_waypoints: list[RouteDesignWaypoint] = Field(default_factory=list)
    station_ids: list[int] | None = Field(default=None, min_length=2)
    station_overrides: list[RouteStationOverride] | None = None
    excluded_locations: list[BusRoutePoint] | None = Field(default=None, max_length=50)
    direction_rules: list[DirectionRule] | None = Field(default=None, max_length=5)
    design_mode: str | None = Field(default=None, pattern="^(manual|road)$")


@router.patch("/{route_id}/geometry", response_model=RouteResponse)
def update_route_geometry(
    route_id: int,
    geometry_data: RouteGeometryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)
    route = get_route_or_404(db, route_id)
    db.refresh(route, with_for_update=True)
    from app.services.resource_archive_service import require_not_archived
    require_not_archived(route)
    check_university_access(current_user=current_user, university_id=route.university_id)
    for point in geometry_data.coordinates:
        if len(point) != 2 or not (-180 <= point[0] <= 180) or not (-90 <= point[1] <= 90):
            raise HTTPException(status_code=400, detail="مختصات مسیر نامعتبر است")
    from app.models.route_station import RouteStation
    from app.models.station import Station
    from app.services.route_geometry import route_segments, station_positions, effective_station, station_overrides
    rows = (db.query(RouteStation, Station).join(Station, Station.id == RouteStation.station_id)
        .filter(RouteStation.route_id == route.id).order_by(RouteStation.stop_order).all())
    if geometry_data.station_ids is not None:
        ids = geometry_data.station_ids
        if len(set(ids)) != len(ids):
            raise HTTPException(status_code=400, detail="ایستگاه تکراری مجاز نیست")
        stations = (db.query(Station).filter(Station.id.in_(ids),
            Station.university_id == route.university_id, Station.is_active.is_(True)).all())
        by_id = {station.id: station for station in stations}
        if len(by_id) != len(ids):
            raise HTTPException(status_code=400, detail="ایستگاه نامعتبر یا غیرفعال است")
        ordered = [by_id[id_] for id_ in ids]
    else:
        ordered = [station for _, station in rows]
    geometry = {"type": "LineString", "coordinates": geometry_data.coordinates}
    rules = ([rule.model_dump() for rule in geometry_data.direction_rules]
             if geometry_data.direction_rules is not None else (route.geometry or {}).get("direction_rules", []))
    from app.services.bus_routing import violates_direction
    if any(violates_direction(geometry_data.coordinates, rule["coordinates"]) for rule in rules):
        raise HTTPException(status_code=422, detail="مسیر با جهت مجاز تعیین‌شده سازگار نیست.")
    geometry["direction_rules"] = rules
    geometry["design_mode"] = geometry_data.design_mode or (route.geometry or {}).get("design_mode", "road")
    if len(ordered) < 2:
        raise HTTPException(status_code=400, detail="حداقل دو ایستگاه لازم است")
    route_station_ids = {station.id for station in ordered}
    if geometry_data.station_overrides is None:
        overrides = {id_: point for id_, point in station_overrides(route.geometry).items() if id_ in route_station_ids}
    else:
        overrides = {point.station_id: point.model_dump() for point in geometry_data.station_overrides}
        if len(overrides) != len(geometry_data.station_overrides) or not set(overrides).issubset(route_station_ids):
            raise HTTPException(status_code=400, detail="موقعیت اختصاصی باید متعلق به ایستگاه‌های همین مسیر باشد")
    positions = station_positions(route_segments(geometry), [effective_station(s, overrides) for s in ordered])
    if len(ordered) < 2 or any(p is None or p[0] > 100 for p in positions):
        raise HTTPException(status_code=400, detail="حداقل دو ایستگاه دارای مختصات نزدیک مسیر لازم است")
    if any(point.segment >= len(ordered) - 1 for point in geometry_data.design_waypoints):
        raise HTTPException(status_code=400, detail="نقطه میانی برای ترتیب ایستگاه‌ها نامعتبر است")
    from app.services.resource_archive_service import freeze_route_history
    freeze_route_history(db, route.id)
    geometry["design_waypoints"] = [point.model_dump() for point in geometry_data.design_waypoints]
    geometry["station_ids"] = [station.id for station in ordered]
    geometry["station_overrides"] = list(overrides.values())
    if geometry_data.excluded_locations is not None:
        geometry["excluded_locations"] = [point.model_dump() for point in geometry_data.excluded_locations]
    elif route.geometry:
        geometry["excluded_locations"] = route.geometry.get("excluded_locations", [])
    if geometry_data.station_ids is not None:
        existing = {station.id: relation for relation, station in rows}
        wanted = set(geometry_data.station_ids)
        # Move old orders out of the target range before assigning new orders.
        offset = max([rel.stop_order for rel, _ in rows] + [len(ordered)]) + len(ordered) + 1
        for relation, station in rows:
            if station.id not in wanted:
                db.delete(relation)
            else:
                relation.stop_order += offset
        db.flush()
        for order, station in enumerate(ordered, start=1):
            relation = existing.get(station.id)
            if relation is None:
                relation = RouteStation(route_id=route.id, station_id=station.id)
                db.add(relation)
            relation.stop_order = order
    route.geometry = geometry
    if geometry_data.direction is not None:
        route.direction = geometry_data.direction
    route.geometry_version = (route.geometry_version or 0) + 1
    try:
        db.commit()
        db.refresh(route)
    except Exception:
        db.rollback()
        raise
    return route


@router.delete("/{route_id}", response_model=RouteResponse)
def archive_route(route_id: int, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    from app.services.resource_archive_service import archive_resource
    check_management_role(current_user)
    route = get_route_or_404(db=db, route_id=route_id)
    check_university_access(current_user=current_user, university_id=route.university_id)
    return archive_resource(db, route)

class BusRouteRequest(BaseModel):
    points: list[BusRoutePoint] = Field(min_length=2, max_length=50)
    excluded_locations: list[BusRoutePoint] = Field(default_factory=list, max_length=50)
    direction_rules: list[DirectionRule] = Field(default_factory=list, max_length=5)


@router.post("/calculate-bus")
def calculate_bus_route_endpoint(
    data: BusRouteRequest,
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)
    from app.services.bus_routing import calculate_bus_route
    return calculate_bus_route([(point.lat, point.lng) for point in data.points],
                               [(point.lat, point.lng) for point in data.excluded_locations],
                               [rule.coordinates for rule in data.direction_rules])
