# استقرار «هم‌مسیر» روی سرور (کنار پروژه‌ی دیگر)

فرض‌ها: Ubuntu، Docker + Docker Compose و Nginx روی سرور نصب است (پروژه‌ی دیگر هم از Nginx استفاده می‌کند).
همه‌چیز روی **یک زیردامنه** است، مثلاً `transport.example.ir`:

| آدرس | چیست |
|---|---|
| `https://transport.example.ir/` | پنل مدیریت |
| `https://transport.example.ir/api/...` | API (برای پنل و هر دو اپ) |
| `https://transport.example.ir/download/` | دانلود مستقیم APK ها |

تداخلی با پروژه‌ی دیگر نیست: نام پروژه‌ی Docker جداست (`hammasir`)، دیتابیس بیرون باز نمی‌شود و API فقط روی `127.0.0.1:8001` گوش می‌دهد. اگر پورت ۸۰۰۱ روی سرور آزاد نیست، در `docker-compose.yml` عدد را عوض کنید و همان را در فایل Nginx بگذارید.

## ۱) DNS
در پنل دامنه یک رکورد **A** برای زیردامنه بسازید که به IP سرور اشاره کند.

## ۲) بک‌اند
```bash
sudo mkdir -p /opt/hammasir && cd /opt/hammasir
git clone https://github.com/miyandari/student-transport.git backend
cd backend
cp deploy/.env.example deploy/.env
nano deploy/.env        # رمز دیتابیس و SECRET_KEY را بگذارید  (openssl rand -hex 32)
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f api   # باید migration اجرا و سرور بالا بیاید
curl http://127.0.0.1:8001/openapi.json | head -c 100   # آزمایش محلی
```
ساخت اولین مدیر ارشد (به‌صورت تعاملی):
```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec api python create_admin.py
```

## ۳) پنل مدیریت (روی کامپیوتر خودتان build کنید)
```powershell
cd F:\project\hammasir_admin
npm ci
npm run build
# پوشه‌ی dist را به سرور بفرستید:
scp -r dist/* USER@SERVER:/tmp/panel/
```
روی سرور:
```bash
sudo mkdir -p /var/www/hammasir/panel /var/www/hammasir/download
sudo cp -r /tmp/panel/* /var/www/hammasir/panel/
```

## ۴) Nginx و HTTPS
```bash
sudo cp /opt/hammasir/backend/deploy/hammasir.nginx.conf /etc/nginx/sites-available/hammasir.conf
sudo sed -i 's/YOUR_SUBDOMAIN/transport.example.ir/' /etc/nginx/sites-available/hammasir.conf   # زیردامنه‌ی خودتان
sudo ln -s /etc/nginx/sites-available/hammasir.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d transport.example.ir     # گواهی TLS رایگان (یا گواهی دانشگاه)
```

## ۵) ساخت و انتشار اپ‌ها (روی کامپیوتر خودتان)
آدرس API باید با **https** و پیشوند `/api` باشد:
```powershell
cd F:\project\hammasir_student
flutter build apk --release --dart-define=API_BASE_URL=https://transport.example.ir/api
cd F:\project\hammasir_driver
flutter build apk --release --dart-define=API_BASE_URL=https://transport.example.ir/api
```
خروجی: `build\app\outputs\flutter-apk\app-release.apk`. به سرور بفرستید:
```powershell
scp F:\project\hammasir_student\build\app\outputs\flutter-apk\app-release.apk USER@SERVER:/tmp/hammasir-student.apk
scp F:\project\hammasir_driver\build\app\outputs\flutter-apk\app-release.apk USER@SERVER:/tmp/hammasir-driver.apk
```
```bash
sudo mv /tmp/hammasir-student.apk /tmp/hammasir-driver.apk /var/www/hammasir/download/
```
لینک‌ها: `https://transport.example.ir/download/hammasir-student.apk` و `.../hammasir-driver.apk`.

نکات:
- کلید امضای (keystore) release را نگه دارید و برای هر به‌روزرسانی از همان استفاده کنید؛ وگرنه کاربران باید اپ را حذف و دوباره نصب کنند.
- سرویس مسیریابی پیش‌فرض (`router.project-osrm.org`) فقط برای آزمایش است؛ برای استفاده‌ی واقعی OSRM اختصاصی بگیرید و با `--dart-define=ROUTING_URL=...` بدهید.
- کاربران برای نصب APK باید «نصب از منابع ناشناس» را برای مرورگر خود فعال کنند.

## ۶) کارهای زمان‌بندی‌شده و پشتیبان
```bash
chmod +x /opt/hammasir/backend/deploy/backup.sh
crontab -e     # محتوای deploy/crontab.example را اضافه کنید
```

## ۷) به‌روزرسانی‌های بعدی
```bash
cd /opt/hammasir/backend && git pull
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build   # migration خودکار اجرا می‌شود
```
پنل: دوباره `npm run build` و کپی `dist` به `/var/www/hammasir/panel/`.

## ۸) بررسی نهایی
- `https://SUBDOMAIN/` صفحه‌ی ورود پنل را نشان بدهد و ورود با مدیر ارشد کار کند.
- `https://SUBDOMAIN/api/docs` باید ۴۰۴ بدهد (عمداً بسته است).
- اپ دانشجو و راننده با همان آدرس وارد شوند.
- با `python create_test_trips.py` (داخل کانتینر) سفر آزمایشی بسازید و تست کنید.
