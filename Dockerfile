FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv/app

# Lapisan dependency dipisah agar perubahan kode tidak memicu install ulang.
COPY requirements.txt .
COPY requirements-ml.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

# Checkpoint NER (±506 MB) TIDAK ikut di-image. Model ini unduh saat runtime
# dari sumber eksternal, atau dipasang manual di environment yang menjalankan
# NER asli. Build argumen ini mengaktifkan model's presence saat build:
#
#   docker build --build-arg INCLUDE_NER_MODEL=1 .
#
# Without it, the image only contains the lightweight runtime.
ARG INCLUDE_NER_MODEL=0
RUN if [ "$INCLUDE_NER_MODEL" = "1" ]; then \
        pip install --no-cache-dir -r requirements-ml.txt && \
        mkdir -p /srv/app/Model-20261025T155233Z-1-001 && \
        cp -r Model-20261025T155233Z-1-001/Model /srv/app/Model-20261025T155233Z-1-001/ ; \
    fi

# HF Spaces mendengarkan $PORT (default 7860). Nilai EXPOSE hanya informatif.
EXPOSE 7860

# Migrasi jalan otomatis sebelum server start. Karena `alembic upgrade head`
# idempoten, menjalankan ulang tidak merusak data yang sudah ada.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
