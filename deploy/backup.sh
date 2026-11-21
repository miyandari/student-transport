#!/bin/sh
# پشتیبان روزانه‌ی دیتابیس؛ در cron اجرا شود. ۱۴ نسخه‌ی آخر نگه داشته می‌شود.
set -e
DIR=/var/backups/hammasir
mkdir -p "$DIR"
cd /opt/hammasir/backend
docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec -T db \
  pg_dump -U hammasir hammasir | gzip > "$DIR/$(date +%F).sql.gz"
find "$DIR" -name '*.sql.gz' -mtime +14 -delete
