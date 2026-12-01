# Versi disamakan dengan `.python-version` (3.13) dan lingkungan test lokal.
# numpy 2.5.x mensyaratkan Python >= 3.12.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv/app

# Dependensi runtime: TANPA torch/transformers. NER produksi memakai
# onnxruntime + tokenizers (lihat requirements.txt), sehingga image tetap
# kecil dan cukup untuk container 1 GB RAM.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

# ---------------------------------------------------------------------------
# Aset NER: folder `onnx/` berisi model int8 (~119 MB), tokenizer, bobot CRF,
# dan label2id. Folder ini TIDAK di-commit ke git.
#
# Sumber aset, berurutan:
#   1. Konteks build  — bila `onnx/` ada di disk saat `docker build`.
#   2. Hugging Face   — bila `HF_MODEL_TOKEN` diberikan (dipakai Railway).
#
# Tanpa keduanya build tetap berhasil; aplikasi harus dijalankan dengan
# NER_BACKEND=fake.
# ---------------------------------------------------------------------------
ARG HF_MODEL_REPO=Kharas1130/sigap-ner-model
ARG HF_MODEL_TOKEN=

# Folder selalu ada (berisi .gitkeep di repo) agar COPY tidak gagal.
COPY onnx /tmp/onnx_seed
RUN set -e; \
    mkdir -p /srv/app/onnx; \
    if [ -f /tmp/onnx_seed/ner_bert_crf_int8.onnx ]; then \
        echo "[ner] memakai aset dari konteks build"; \
        cp -f /tmp/onnx_seed/*.onnx /tmp/onnx_seed/*.json /srv/app/onnx/; \
    elif [ -n "$HF_MODEL_TOKEN" ]; then \
        echo "[ner] mengunduh aset dari HF Hub: $HF_MODEL_REPO"; \
        pip install --no-cache-dir "huggingface_hub==1.27.0"; \
        python -c "from huggingface_hub import snapshot_download; \
snapshot_download(repo_id='$HF_MODEL_REPO', repo_type='model', \
local_dir='/srv/app/onnx', token='$HF_MODEL_TOKEN', \
allow_patterns=['ner_bert_crf_int8.onnx','*.json'])"; \
    else \
        echo "[ner] PERINGATAN: aset NER tidak tersedia, gunakan NER_BACKEND=fake"; \
    fi; \
    rm -rf /tmp/onnx_seed; \
    du -sh /srv/app/onnx || true; \
    ls -la /srv/app/onnx

# Railway memberi PORT; HF Spaces memakai 7860. EXPOSE hanya informatif.
EXPOSE 7860

# Migrasi idempoten: aman dijalankan ulang setiap container start.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
