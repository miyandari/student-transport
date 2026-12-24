"""بارگذاری گروهی دانشجویان با پیش‌نمایش، اعتبارسنجی و گزارش نتیجه هر ردیف."""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.roles import Roles
from app.core.security import hash_password
from app.database import get_db
from app.models.student import Student
from app.models.university import University
from app.models.user import User
from app.services.student_qr_service import ensure_student_qr_token

router = APIRouter(prefix="/student-import", tags=["Student Import"])

MAX_ROWS = 10000
MAX_STUDENT_NUMBER_LENGTH = 50
MAX_NAME_LENGTH = 100
MAX_NATIONAL_ID_LENGTH = 20
MAX_PHONE_LENGTH = 20

GENDER_MAP = {
    "male": "male", "m": "male", "مرد": "male", "آقا": "male", "پسر": "male",
    "female": "female", "f": "female", "زن": "female", "خانم": "female", "دختر": "female",
}
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PHONE_SEPARATORS = re.compile(r"[\s()+\-]")
_PHONE_ALLOWED = re.compile(r"^[0-9۰-۹٠-٩+\s()\-]+$")


class ImportRow(BaseModel):
    student_number: str = ""
    first_name: str = ""
    last_name: str = ""
    gender: str = ""
    national_id: str | None = None
    phone: str | None = None


class ImportRequest(BaseModel):
    university_id: int
    rows: list[ImportRow] = Field(min_length=1, max_length=MAX_ROWS)
    initial_password: str = Field(min_length=8, max_length=64)
    dry_run: bool = True


def _clean(value: str | None) -> str:
    return (value or "").translate(_DIGITS).strip()


def _valid_iranian_national_id(value: str) -> bool:
    """اعتبارسنجی ساختاری و checksum کد ملی ۱۰ رقمی ایران."""
    if not re.fullmatch(r"\d{10}", value):
        return False
    if len(set(value)) == 1:
        return False

    digits = [int(ch) for ch in value]
    total = sum(digits[i] * (10 - i) for i in range(9))
    remainder = total % 11
    expected = remainder if remainder < 2 else 11 - remainder
    return digits[9] == expected


def _normalize_phone(value: str) -> tuple[str | None, str | None]:
    """شماره را به ارقام لاتین و بدون جداکننده تبدیل می‌کند؛ متن اضافی را رد می‌کند."""
    if not _PHONE_ALLOWED.fullmatch(value):
        return None, "شماره تلفن فقط باید شامل رقم و جداکننده‌های مجاز باشد؛ متن اضافی قابل قبول نیست"

    normalized = _PHONE_SEPARATORS.sub("", value.translate(_DIGITS))
    if not normalized:
        return None, None
    if not normalized.isdigit():
        return None, "قالب شماره تلفن نامعتبر است"
    if not 7 <= len(normalized) <= 15:
        return None, "شماره تلفن باید بین ۷ تا ۱۵ رقم داشته باشد"
    if len(normalized) > MAX_PHONE_LENGTH:
        return None, f"طول شماره تلفن نباید بیشتر از {MAX_PHONE_LENGTH} کاراکتر باشد"
    return normalized, None


@router.post("")
def import_students(
    data: ImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in (
        Roles.SUPER_ADMIN,
        Roles.UNIVERSITY_ADMIN,
        Roles.TRANSPORT_MANAGER,
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "شما مجوز بارگذاری دانشجو را ندارید",
        )
    if (
        current_user.role != Roles.SUPER_ADMIN
        and current_user.university_id != data.university_id
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "دسترسی به این دانشگاه ندارید",
        )

    uni = (
        db.query(University)
        .filter(
            University.id == data.university_id,
            University.is_active.is_(True),
        )
        .first()
    )
    if uni is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "دانشگاه پیدا نشد")

    nums = [_clean(r.student_number) for r in data.rows if _clean(r.student_number)]
    nids = [_clean(r.national_id) for r in data.rows if _clean(r.national_id)]

    ex_nums = {
        n for (n,) in db.query(Student.student_number).filter(
            Student.university_id == data.university_id,
            Student.student_number.in_(nums),
        ).all()
    } if nums else set()
    ex_users = {
        u for (u,) in db.query(User.username).filter(User.username.in_(nums)).all()
    } if nums else set()
    ex_nids = {
        n for (n,) in db.query(Student.national_id).filter(
            Student.national_id.in_(nids)
        ).all()
    } if nids else set()

    seen_nums: set[str] = set()
    seen_nids: set[str] = set()
    results: list[dict] = []
    valid_rows: list[tuple[int, str, str, str, str, str | None, str | None]] = []

    for i, row in enumerate(data.rows, start=1):
        num = _clean(row.student_number)
        first_name = _clean(row.first_name)
        last_name = _clean(row.last_name)
        gender = GENDER_MAP.get(_clean(row.gender).lower())
        national_id = _clean(row.national_id) or None
        raw_phone = _clean(row.phone)
        phone: str | None = None
        errors: list[str] = []

        # شماره دانشجویی
        if not num:
            errors.append("شماره دانشجویی خالی است")
        else:
            if not num.isdigit():
                errors.append("شماره دانشجویی باید فقط شامل عدد باشد")
            if num.startswith("0"):
                errors.append("شماره دانشجویی نباید با صفر شروع شود")
            if len(num) > MAX_STUDENT_NUMBER_LENGTH:
                errors.append(f"شماره دانشجویی نباید بیشتر از {MAX_STUDENT_NUMBER_LENGTH} رقم باشد")
            if num in seen_nums:
                errors.append("شماره دانشجویی تکراری در فایل")
            elif num in ex_nums or num in ex_users:
                errors.append("شماره دانشجویی یا نام کاربری قبلاً ثبت شده است")
            seen_nums.add(num)

        # نام و نام خانوادگی
        if not first_name:
            errors.append("نام خالی است")
        elif len(first_name) > MAX_NAME_LENGTH:
            errors.append(f"نام نباید بیشتر از {MAX_NAME_LENGTH} کاراکتر باشد")
        if not last_name:
            errors.append("نام خانوادگی خالی است")
        elif len(last_name) > MAX_NAME_LENGTH:
            errors.append(f"نام خانوادگی نباید بیشتر از {MAX_NAME_LENGTH} کاراکتر باشد")

        # جنسیت
        if gender is None:
            errors.append("جنسیت نامعتبر است؛ مقدار مرد یا زن وارد کنید")

        # کد ملی (اختیاری، اما در صورت ورود باید معتبر باشد)
        if national_id:
            if not national_id.isdigit() or len(national_id) != 10:
                errors.append("کد ملی باید دقیقاً ۱۰ رقم باشد")
            elif not _valid_iranian_national_id(national_id):
                errors.append("کد ملی از نظر رقم کنترلی معتبر نیست")

            if national_id in seen_nids:
                errors.append("کد ملی تکراری در فایل")
            elif national_id in ex_nids:
                errors.append("کد ملی قبلاً در سامانه ثبت شده است")
            seen_nids.add(national_id)

        # تلفن (اختیاری؛ متن اضافه مانند «پدر دانشجو» رد می‌شود)
        if raw_phone:
            phone, phone_error = _normalize_phone(raw_phone)
            if phone_error:
                errors.append(phone_error)

        results.append({
            "row": i,
            "student_number": num,
            "ok": not errors,
            "errors": errors,
        })
        if not errors:
            valid_rows.append((
                i - 1, num, first_name, last_name, gender, national_id, phone
            ))

    valid_count = len(valid_rows)
    invalid_count = len(results) - valid_count
    if data.dry_run:
        return {
            "total": len(results),
            "valid": valid_count,
            "invalid": invalid_count,
            "dry_run": True,
            "results": results,
        }

    password_hash = hash_password(data.initial_password)
    created = 0

    try:
        for result_index, num, first_name, last_name, gender, national_id, phone in valid_rows:
            try:
                # هر ردیف savepoint مستقل دارد تا خطای یک ردیف بقیه را متوقف نکند.
                with db.begin_nested():
                    student = Student(
                        university_id=data.university_id,
                        student_number=num,
                        first_name=first_name,
                        last_name=last_name,
                        gender=gender,
                        national_id=national_id,
                        phone=phone,
                        is_active=True,
                    )
                    db.add(student)
                    db.flush()
                    ensure_student_qr_token(db, student, commit=False)
                    db.add(User(
                        university_id=data.university_id,
                        student_id=student.id,
                        username=num,
                        password_hash=password_hash,
                        first_name=first_name,
                        last_name=last_name,
                        phone=phone,
                        role=Roles.STUDENT,
                        is_active=True,
                        must_change_password=True,
                    ))
                    db.flush()
                created += 1
            except IntegrityError:
                results[result_index]["ok"] = False
                results[result_index]["errors"].append(
                    "ثبت ردیف به‌دلیل تداخل اطلاعات یکتا انجام نشد؛ شماره دانشجویی یا کد ملی را بررسی کنید"
                )
            except DataError:
                results[result_index]["ok"] = False
                results[result_index]["errors"].append(
                    "یکی از مقادیر از محدودیت نوع یا طول فیلد پایگاه داده خارج است"
                )

        db.commit()
    except Exception:
        db.rollback()
        raise

    failed = len(results) - created
    return {
        "total": len(results),
        "valid": created,
        "invalid": failed,
        "created": created,
        "failed": failed,
        "dry_run": False,
        "results": results,
    }
