from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.service import Service
from app.models.schedule import Schedule
from app.models.contract import Contract
from app.models.contract_driver import ContractDriver
from app.models.contract_vehicle import ContractVehicle
from app.models.driver import Driver
from app.models.vehicle import Vehicle
from app.models.trip import Trip
from app.schemas.schedule import ScheduleCreate, ScheduleResponse
from app.core.dependencies import (
    get_current_user,
    check_university_access,
    check_company_user,
    check_company_contract_access,
)
from app.core.roles import Roles
from app.services.schedule_defaults import apply_defaults_to_future_trips, validate_schedule_defaults

from app.services.schedule_service import (
    get_schedule,
    create_schedule,
    get_schedules,
    update_schedule,
    update_schedule_status,
)


router = APIRouter(
    prefix="/schedules",
    tags=["Schedules"],
)


MANAGEMENT_ROLES = {
    Roles.SUPER_ADMIN,
    Roles.UNIVERSITY_ADMIN,
    Roles.TRANSPORT_MANAGER,
    Roles.COMPANY_ADMIN,
}


VIEW_ROLES = {
    Roles.SUPER_ADMIN,
    Roles.UNIVERSITY_ADMIN,
    Roles.TRANSPORT_MANAGER,
    Roles.COMPANY_ADMIN,
    Roles.DRIVER,
    Roles.STUDENT,
}


def check_management_role(
    current_user: User,
) -> None:
    if current_user.role not in MANAGEMENT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما مجوز مدیریت برنامه زمانی را ندارید",
        )


def check_view_role(
    current_user: User,
) -> None:
    if current_user.role not in VIEW_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما مجوز مشاهده برنامه‌های زمانی را ندارید",
        )


def get_schedule_or_404(
    db: Session,
    schedule_id: int,
) -> Schedule:
    if schedule_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="شناسه برنامه زمانی نامعتبر است",
        )

    schedule = (
        db.query(Schedule)
        .filter(
            Schedule.id == schedule_id,
        )
        .first()
    )

    if schedule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="برنامه زمانی موردنظر پیدا نشد",
        )

    return schedule


def get_active_service(
    db: Session,
    service_id: int,
) -> Service:
    if service_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="شناسه سرویس نامعتبر است",
        )

    service = (
        db.query(Service)
        .filter(
            Service.id == service_id,
            Service.is_active.is_(True),
        )
        .first()
    )

    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="سرویس موردنظر پیدا نشد یا غیرفعال است",
        )

    return service


def check_company_service_access(
    db: Session,
    current_user: User,
    service: Service,
) -> Contract:
    check_company_user(current_user)

    if service.contract_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="این سرویس تحت قرارداد شرکت قرار ندارد",
        )

    contract = check_company_contract_access(
        db=db,
        current_user=current_user,
        contract_id=service.contract_id,
    )

    if contract.university_id != service.university_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="اطلاعات سرویس و قرارداد با یکدیگر سازگار نیستند",
        )

    return contract


def check_schedule_company_access(
    db: Session,
    current_user: User,
    schedule: Schedule,
) -> Service:
    if schedule.service_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="سرویس برنامه زمانی نامعتبر است",
        )

    service = (
        db.query(Service)
        .filter(
            Service.id == schedule.service_id,
            Service.is_active.is_(True),
        )
        .first()
    )

    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="سرویس برنامه زمانی پیدا نشد یا غیرفعال است",
        )

    if service.university_id != schedule.university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="دانشگاه برنامه زمانی و سرویس یکسان نیستند",
        )

    check_company_service_access(
        db,
        current_user,
        service,
    )

    return service


def validate_service_for_schedule(
    db: Session,
    current_user: User,
    university_id: int,
    service_id: int,
) -> Service:
    if university_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="شناسه دانشگاه نامعتبر است",
        )

    service = get_active_service(
        db,
        service_id,
    )

    if service.university_id != university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="سرویس انتخاب‌شده متعلق به این دانشگاه نیست",
        )

    if current_user.role == Roles.COMPANY_ADMIN:
        check_company_service_access(
            db,
            current_user,
            service,
        )
    else:
        check_university_access(
            current_user,
            university_id,
        )

    return service


@router.post(
    "/",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule_endpoint(
    data: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)

    service = validate_service_for_schedule(
        db,
        current_user,
        data.university_id,
        data.service_id,
    )

    validate_schedule_defaults(
        db,
        service=service,
        driver_id=data.default_driver_id,
        vehicle_id=data.default_vehicle_id,
    )

    schedule = create_schedule(
        db,
        university_id=data.university_id,
        service_id=data.service_id,
        day_of_week=data.day_of_week,
        departure_time=data.departure_time,
        arrival_time=data.arrival_time,
        schedule_type=data.schedule_type,
        is_active=data.is_active,
    )

    schedule.default_driver_id = data.default_driver_id
    schedule.default_vehicle_id = data.default_vehicle_id
    db.commit()
    db.refresh(schedule)

    return schedule


@router.get(
    "/",
    response_model=list[ScheduleResponse],
)
def get_schedules_endpoint(
    service_id: int | None = None,
    day_of_week: int | None = None,
    is_active: bool | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_view_role(current_user)

    if service_id is not None and service_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="شناسه سرویس نامعتبر است",
        )

    if day_of_week is not None and not 0 <= day_of_week <= 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="روز هفته نامعتبر است",
        )

    if current_user.role == Roles.COMPANY_ADMIN:
        check_company_user(current_user)

        if current_user.transport_company_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب کاربری شرکت به شرکت حمل‌ونقلی متصل نیست",
            )

        query = (
            db.query(Schedule)
            .join(
                Service,
                Service.id == Schedule.service_id,
            )
            .join(
                Contract,
                Contract.id == Service.contract_id,
            )
            .filter(
                Service.contract_id.isnot(None),
                Service.is_active.is_(True),
                Contract.is_active.is_(True),
                Contract.transport_company_id
                == current_user.transport_company_id,
            )
        )

        if service_id is not None:
            query = query.filter(
                Schedule.service_id == service_id
            )

        if day_of_week is not None:
            query = query.filter(
                Schedule.day_of_week == day_of_week
            )

        if is_active is not None:
            query = query.filter(
                Schedule.is_active == is_active
            )

        return (
            query
            .order_by(
                Schedule.day_of_week,
                Schedule.departure_time,
            )
            .all()
        )

    if current_user.role == Roles.SUPER_ADMIN:
        university_id = None
    else:
        if current_user.university_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب کاربری شما به دانشگاهی متصل نیست",
            )

        university_id = current_user.university_id

    return get_schedules(
        db,
        university_id=university_id,
        service_id=service_id,
        day_of_week=day_of_week,
        is_active=is_active,
    )


@router.get("/available-resources")
def get_schedule_resources(
    service_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)
    service = get_active_service(db, service_id)
    validate_service_for_schedule(db, current_user, service.university_id, service.id)
    if service.contract_id is None:
        return {"drivers": [], "vehicles": []}

    drivers = (db.query(Driver)
        .join(ContractDriver, ContractDriver.driver_id == Driver.id)
        .filter(ContractDriver.contract_id == service.contract_id,
                ContractDriver.is_active.is_(True), Driver.is_active.is_(True),
                Driver.university_id == service.university_id)
        .order_by(Driver.last_name, Driver.first_name).all())
    vehicles = (db.query(Vehicle)
        .join(ContractVehicle, ContractVehicle.vehicle_id == Vehicle.id)
        .filter(ContractVehicle.contract_id == service.contract_id,
                ContractVehicle.is_active.is_(True), Vehicle.is_active.is_(True),
                Vehicle.university_id == service.university_id)
        .order_by(Vehicle.plate_number).all())
    return {
        "drivers": [{"id": d.id, "first_name": d.first_name, "last_name": d.last_name} for d in drivers],
        "vehicles": [{"id": v.id, "plate_number": v.plate_number, "capacity": v.capacity, "driver_id": v.driver_id} for v in vehicles],
    }


@router.get(
    "/{schedule_id}",
    response_model=ScheduleResponse,
)
def get_schedule_endpoint(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_view_role(current_user)

    schedule = get_schedule_or_404(
        db,
        schedule_id,
    )

    if current_user.role == Roles.COMPANY_ADMIN:
        check_schedule_company_access(
            db,
            current_user,
            schedule,
        )
    else:
        check_university_access(
            current_user,
            schedule.university_id,
        )

    return schedule


@router.patch(
    "/{schedule_id}",
    response_model=ScheduleResponse,
)
def update_schedule_endpoint(
    schedule_id: int,
    data: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)

    schedule = get_schedule_or_404(
        db,
        schedule_id,
    )

    if current_user.role == Roles.COMPANY_ADMIN:
        check_schedule_company_access(
            db,
            current_user,
            schedule,
        )

        if data.university_id != schedule.university_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="امکان تغییر دانشگاه برنامه زمانی وجود ندارد",
            )

        validate_service_for_schedule(
            db,
            current_user,
            data.university_id,
            data.service_id,
        )

    else:
        check_university_access(
            current_user,
            schedule.university_id,
        )

        if data.university_id != schedule.university_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="امکان تغییر دانشگاه برنامه زمانی وجود ندارد",
            )

        validate_service_for_schedule(
            db,
            current_user,
            data.university_id,
            data.service_id,
        )

    # پیش‌فرض‌ها فقط وقتی در بدنه آمده باشند تغییر می‌کنند (کلاینت‌های قدیمی آن‌ها را پاک نمی‌کنند)
    change_driver = "default_driver_id" in data.model_fields_set
    change_vehicle = "default_vehicle_id" in data.model_fields_set
    new_driver = data.default_driver_id if change_driver else schedule.default_driver_id
    new_vehicle = data.default_vehicle_id if change_vehicle else schedule.default_vehicle_id

    if change_driver or change_vehicle:
        service = get_active_service(db, data.service_id)
        validate_schedule_defaults(db, service=service, driver_id=new_driver, vehicle_id=new_vehicle)

    updated = update_schedule(
        db,
        schedule_id=schedule_id,
        university_id=data.university_id,
        service_id=data.service_id,
        day_of_week=data.day_of_week,
        departure_time=data.departure_time,
        arrival_time=data.arrival_time,
        schedule_type=data.schedule_type,
        is_active=data.is_active,
    )

    if change_driver or change_vehicle:
        updated.default_driver_id = new_driver
        updated.default_vehicle_id = new_vehicle
        db.commit()
        db.refresh(updated)

    return updated


@router.post(
    "/{schedule_id}/apply-defaults",
)
def apply_schedule_defaults_endpoint(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """راننده/خودروی پیش‌فرض فعلی را روی سفرهای آینده‌ی هنوز شروع‌نشده‌ی این برنامه اعمال می‌کند."""
    check_management_role(current_user)
    schedule = get_schedule_or_404(db, schedule_id)

    if current_user.role == Roles.COMPANY_ADMIN:
        check_schedule_company_access(db, current_user, schedule)
    else:
        check_university_access(current_user, schedule.university_id)

    if schedule.default_driver_id is None and schedule.default_vehicle_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="برای این برنامه راننده یا خودروی پیش‌فرض تعریف نشده است",
        )

    try:
        result = apply_defaults_to_future_trips(db, schedule, current_user)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return result


@router.patch(
    "/{schedule_id}/status",
    response_model=ScheduleResponse,
)
def update_schedule_status_endpoint(
    schedule_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)

    schedule = get_schedule_or_404(
        db,
        schedule_id,
    )

    if current_user.role == Roles.COMPANY_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تغییر وضعیت فعال/غیرفعال برنامه زمانی فقط توسط مدیریت دانشگاه انجام می‌شود",
        )

    check_university_access(
        current_user,
        schedule.university_id,
    )

    return update_schedule_status(
        db,
        schedule_id=schedule_id,
        is_active=is_active,
    )


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule_endpoint(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_management_role(current_user)
    schedule = get_schedule_or_404(db, schedule_id)
    if current_user.role == Roles.COMPANY_ADMIN:
        raise HTTPException(status_code=403, detail="حذف برنامه فقط توسط مدیریت دانشگاه انجام می‌شود")
    check_university_access(current_user, schedule.university_id)
    try:
        # Existing trips remain available for reporting and operation.
        db.query(Trip).filter(Trip.schedule_id == schedule.id).update(
            {Trip.schedule_id: None}, synchronize_session=False
        )
        db.delete(schedule)
        db.commit()
    except Exception:
        db.rollback()
        raise
