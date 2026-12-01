#!/bin/sh
# Startup produksi: log diagnosa aman (tanpa nilai rahasia), migrasi, lalu API.
set -e

echo "[sigap] APP_ENV=${APP_ENV:-<unset>}"
if [ -n "${DATABASE_URL}" ]; then
    echo "[sigap] DATABASE_URL=set"
else
    echo "[sigap] DATABASE_URL=MISSING — wajib di Railway untuk Neon"
fi
echo "[sigap] NER_BACKEND=${NER_BACKEND:-fake}"
echo "[sigap] alembic upgrade head..."
if ! alembic upgrade head; then
    echo "[sigap] alembic GAGAL — cek branch deploy, revisi Neon, dan koneksi DB"
    exit 1
fi
echo "[sigap] uvicorn pada port ${PORT:-7860}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
