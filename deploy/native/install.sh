#!/bin/bash
# نصب بدون Docker روی Ubuntu/Debian (مناسب سرورهای ایران که Docker Hub در دسترس نیست).
# اجرا (به‌عنوان root) از ریشه‌ی پروژه‌ی بک‌اند:
#   cd /opt/hammasir/backend && sudo bash deploy/native/install.sh transport.example.ir
set -euo pipefail

DOMAIN="${1:?استفاده: bash deploy/native/install.sh زیردامنه   (مثلاً transport.example.ir)}"
APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
PORT=8001

echo ">>> نصب بسته‌های سیستمی"
export DEBIAN_FRONTEND=noninteractive
apt-get update
# اگر Caddy از قبل روی سرور است (پروژه‌ی دیگر)، Nginx نصب نمی‌شود تا پورت ۸۰/۴۴۳ تداخل نکند
if systemctl is-active --quiet caddy; then WEB=caddy; else WEB=nginx; fi
echo "   وب‌سرور: $WEB"
apt-get install -y python3 python3-venv python3-pip postgresql openssl
[ "$WEB" = nginx ] && apt-get install -y nginx certbot python3-certbot-nginx

echo ">>> کاربر سرویس و دیتابیس"
id hammasir >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin hammasir

if [ ! -f "$APP_DIR/.env" ]; then
  DB_PASS="$(openssl rand -hex 16)"
  SECRET="$(openssl rand -hex 32)"
  sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hammasir') THEN
    CREATE ROLE hammasir LOGIN PASSWORD '$DB_PASS';
  ELSE
    ALTER ROLE hammasir PASSWORD '$DB_PASS';
  END IF;
END \$\$;
SQL
  sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='hammasir'" | grep -q 1 \
    || sudo -u postgres createdb -O hammasir hammasir
  cat > "$APP_DIR/.env" <<ENV
DATABASE_URL=postgresql://hammasir:$DB_PASS@127.0.0.1:5432/hammasir
SECRET_KEY=$SECRET
ENV
  echo "   فایل .env ساخته شد (رمزها تصادفی‌اند)"
else
  echo "   .env از قبل وجود دارد؛ دست نمی‌زنم"
fi
chmod 600 "$APP_DIR/.env"

echo ">>> محیط پایتون و وابستگی‌ها"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"
chown -R hammasir:hammasir "$APP_DIR"

echo ">>> migration دیتابیس"
(cd "$APP_DIR" && sudo -u hammasir "$APP_DIR/venv/bin/alembic" upgrade head)

echo ">>> سرویس systemd"
cat > /etc/systemd/system/hammasir-api.service <<UNIT
[Unit]
Description=Hammasir API
After=network.target postgresql.service

[Service]
User=hammasir
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $PORT --workers 2 --proxy-headers
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now hammasir-api
sleep 3
curl -fsS "http://127.0.0.1:$PORT/openapi.json" >/dev/null && echo "   API بالا آمد" || { echo "!!! API بالا نیامد: journalctl -u hammasir-api -n 50"; exit 1; }

mkdir -p /var/www/hammasir/panel /var/www/hammasir/download
chmod -R a+rX /var/www/hammasir
if [ "$WEB" = caddy ]; then
  echo ">>> Caddy"
  sed "s/YOUR_SUBDOMAIN/$DOMAIN/" "$APP_DIR/deploy/hammasir.Caddyfile" > /etc/caddy/hammasir.caddy
  if ! grep -q "import /etc/caddy/hammasir.caddy" /etc/caddy/Caddyfile; then
    cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.bak-$(date +%s)"
    printf '\nimport /etc/caddy/hammasir.caddy\n' >> /etc/caddy/Caddyfile
  fi
  if caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile; then
    systemctl reload caddy
  else
    echo "!!! تنظیم Caddy نامعتبر است؛ فایل اصلی را از Caddyfile.bak-* برگردانید. Caddy دست نخورد."
    exit 1
  fi
else
  echo ">>> Nginx"
  sed "s/YOUR_SUBDOMAIN/$DOMAIN/" "$APP_DIR/deploy/hammasir.nginx.conf" > /etc/nginx/sites-available/hammasir.conf
  ln -sf /etc/nginx/sites-available/hammasir.conf /etc/nginx/sites-enabled/hammasir.conf
  nginx -t && systemctl reload nginx
fi

echo ">>> کارهای زمان‌بندی‌شده و پشتیبان"
mkdir -p /var/backups/hammasir
cat > /etc/cron.d/hammasir <<CRON
0 2 * * * hammasir cd $APP_DIR && $APP_DIR/venv/bin/python -m app.jobs.generate_trips --days 3 >> /var/log/hammasir-jobs.log 2>&1
0 * * * * hammasir cd $APP_DIR && $APP_DIR/venv/bin/python -m app.jobs.close_stale_trips >> /var/log/hammasir-jobs.log 2>&1
0 3 * * * postgres pg_dump hammasir | gzip > /var/backups/hammasir/\$(date +\%F).sql.gz && find /var/backups/hammasir -name '*.sql.gz' -mtime +14 -delete
CRON
chmod 644 /etc/cron.d/hammasir
touch /var/log/hammasir-jobs.log && chown hammasir /var/log/hammasir-jobs.log
chown postgres /var/backups/hammasir

cat <<DONE

تمام شد. مراحل بعد:
  1) ساخت مدیر ارشد:   cd $APP_DIR && sudo -u hammasir venv/bin/python create_admin.py
  2) HTTPS: اگر Caddy است خودکار گرفته می‌شود؛ اگر Nginx است:  certbot --nginx -d $DOMAIN
  3) آپلود پنل در /var/www/hammasir/panel و APK ها در /var/www/hammasir/download
DONE
