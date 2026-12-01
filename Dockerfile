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
COPY scripts/docker_entrypoint.sh /usr/local/bin/docker_entrypoint.sh
RUN chmod +x /usr/local/bin/docker_entrypoint.sh

# ---------------------------------------------------------------------------
# Aset NER: folder `onnx/` berisi model int8 (~119 MB), tokenizer, bobot CRF,
# dan label2id. Hanya `onnx/.gitkeep` di git; berkas model di HF atau build context.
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

# Folder selalu ada di git (onnx/.gitkeep) agar COPY tidak gagal di Railway.
COPY onnx /tmp/onnx_seed
COPY scripts/download_ner_hf.py /tmp/download_ner_hf.py
RUN set -e; \
    mkdir -p /srv/app/onnx; \
    if [ -f /tmp/onnx_seed/ner_bert_crf_int8.onnx ]; then \
        echo "[ner] memakai aset dari konteks build"; \
        cp -f /tmp/onnx_seed/*.onnx /tmp/onnx_seed/*.json /srv/app/onnx/; \
    elif [ -n "${HF_MODEL_TOKEN}" ]; then \
        echo "[ner] mengunduh aset dari HF Hub: ${HF_MODEL_REPO}"; \
        pip install --no-cache-dir "huggingface_hub==1.27.0"; \
        export HF_MODEL_REPO="${HF_MODEL_REPO}" HF_MODEL_TOKEN="${HF_MODEL_TOKEN}"; \
        python /tmp/download_ner_hf.py; \
    else \
        echo "[ner] PERINGATAN: aset NER tidak tersedia, gunakan NER_BACKEND=fake"; \
    fi; \
    rm -rf /tmp/onnx_seed /tmp/download_ner_hf.py; \
    du -sh /srv/app/onnx || true; \
    ls -la /srv/app/onnx

# Railway memberi PORT; HF Spaces memakai 7860. EXPOSE hanya informatif.
EXPOSE 7860

# Migrasi idempoten: aman dijalankan ulang setiap container start.
CMD ["/usr/local/bin/docker_entrypoint.sh"]
