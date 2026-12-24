from pydantic import BaseModel, Field, field_validator
import re


ALLOWED_GENDERS = {"male", "female"}
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _valid_iranian_national_id(value: str) -> bool:
    if not re.fullmatch(r"\d{10}", value) or len(set(value)) == 1:
        return False
    digits = [int(ch) for ch in value]
    remainder = sum(digits[i] * (10 - i) for i in range(9)) % 11
    expected = remainder if remainder < 2 else 11 - remainder
    return digits[9] == expected


class StudentCreate(BaseModel):
    university_id: int

    student_number: str = Field(min_length=1, max_length=50)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    gender: str
    national_id: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    is_active: bool = True

    @field_validator("student_number", mode="before")
    @classmethod
    def normalize_student_number(cls, value):
        if value is None:
            return value
        value = str(value).translate(_DIGITS).strip()
        if not value.isdigit():
            raise ValueError("شماره دانشجویی باید فقط شامل عدد باشد")
        if value.startswith("0"):
            raise ValueError("شماره دانشجویی نباید با صفر شروع شود")
        return value

    @field_validator("national_id", mode="before")
    @classmethod
    def normalize_national_id(cls, value):
        if value is None or str(value).strip() == "":
            return None
        value = str(value).translate(_DIGITS).strip()
        if not _valid_iranian_national_id(value):
            raise ValueError("کد ملی باید ۱۰ رقم معتبر باشد")
        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):
        if value is None or str(value).strip() == "":
            return None
        value = str(value).translate(_DIGITS).strip()
        if not re.fullmatch(r"[0-9+\s()\-]+", value):
            raise ValueError("شماره تلفن فقط باید شامل رقم و جداکننده‌های مجاز باشد")
        normalized = re.sub(r"[\s()+\-]", "", value)
        if not normalized.isdigit() or not 7 <= len(normalized) <= 15:
            raise ValueError("شماره تلفن باید بین ۷ تا ۱۵ رقم داشته باشد")
        return normalized

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in ALLOWED_GENDERS:
            raise ValueError("جنسیت باید male یا female باشد")
        return value


class StudentResponse(BaseModel):
    id: int
    university_id: int
    student_number: str
    first_name: str
    last_name: str
    gender: str
    national_id: str | None
    phone: str | None
    is_active: bool

    class Config:
        from_attributes = True


class StudentCreateWithAccount(StudentCreate):
    initial_password: str = Field(min_length=8, max_length=64)
