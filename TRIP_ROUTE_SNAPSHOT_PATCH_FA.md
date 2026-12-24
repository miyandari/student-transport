# اصلاحیه Snapshot مسیر سفر

این بسته برای نسخه Local بک‌اند هم‌مسیر تهیه شده است.

## رفتار

- تا پیش از شروع سفر، endpoint جدید آخرین مسیر ذخیره‌شده سرویس را برمی‌گرداند.
- هنگام تغییر وضعیت سفر به `in_progress`، هندسه مسیر و مشخصات ایستگاه‌ها در همان Trip ذخیره می‌شود.
- پس از شروع سفر، ویرایش Route یا ایستگاه‌های مسیر روی Snapshot آن Trip اثر ندارد.
- سفرهای جدید هنگام شروع، نسخه جاری مسیر را دریافت می‌کنند.
- سفرهایی که هنگام اجرای Migration از قبل `in_progress` هستند، در Migration با نسخه فعلی مسیرشان مقداردهی می‌شوند.

## فایل‌ها

فایل‌ها را با حفظ ساختار پوشه‌ها در پروژه زیر جایگزین/اضافه کنید:

`F:\project\student-transport`

- `app/models/trip.py`
- `app/services/trip_route_snapshot_service.py` (جدید)
- `app/services/trip_service.py`
- `app/schemas/trip.py`
- `app/api/trips.py`
- `app/api/route_stations.py`
- `alembic/versions/c4d8e2a71f90_add_trip_route_snapshot.py` (جدید)
- `tests/test_trip_route_snapshot_payload.py` (جدید)

## Migration

این Migration به revision فعلی `a71c9e4d2b60` وابسته است.

پس از اعمال فایل‌ها، ابتدا وضعیت را بررسی کنید:

```powershell
python -m alembic heads
python -m alembic current
```

سپس در محیط Local:

```powershell
python -m alembic upgrade head
```

## API جدید

`GET /trips/{trip_id}/route`

خروجی شامل موارد زیر است:

- `trip_id`
- `is_snapshot`: اگر `true` باشد، مسیر ثابت‌شده زمان شروع سفر است.
- `snapshot_created_at`
- `route`: هندسه و فهرست ایستگاه‌های مسیر

برای سفر شروع‌نشده، `route` آخرین نسخه فعلی مسیر سرویس است. پس از شروع سفر، از Snapshot ذخیره‌شده همان Trip برمی‌گردد.

## تست انجام‌شده هنگام آماده‌سازی بسته

- کامپایل نحوی تمام فایل‌های تغییرکرده: موفق
- تست واحد ساخت payload و ترتیب ایستگاه‌ها: `1 passed`

این تست با SQLite حافظه‌ای اجرا شده است؛ اجرای Migration و تست یکپارچه با PostgreSQL باید در محیط Local پروژه انجام شود.

## نکته مهم درباره اپ‌ها

این تغییر بک‌اند مسیر مؤثر هر سفر را در endpoint جدید ارائه می‌کند. برای اینکه اپ دانشجو و راننده از Snapshot استفاده کنند، در مرحله بعد باید درخواست دریافت مسیر را به `GET /trips/{trip_id}/route` منتقل کنیم. تا آن زمان کلاینت‌هایی که همچنان فقط `GET /routes/{route_id}` را صدا می‌زنند، مسیر جاری Route را می‌گیرند و Snapshot سفر را مصرف نمی‌کنند.
