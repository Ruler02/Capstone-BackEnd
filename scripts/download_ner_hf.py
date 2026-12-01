"""Unduh aset NER ONNX dari Hugging Face saat Docker build.

Token dibaca dari env `HF_MODEL_TOKEN` — jangan hard-code atau cetak ke log.
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    repo = os.environ.get("HF_MODEL_REPO", "Kharas1130/sigap-ner-model")
    token = os.environ.get("HF_MODEL_TOKEN")
    if not token:
        print("[ner] HF_MODEL_TOKEN tidak diset, unduhan dilewati", file=sys.stderr)
        return 1

    dest = os.environ.get("NER_DOWNLOAD_DIR", "/srv/app/onnx")
    os.makedirs(dest, exist_ok=True)

    from huggingface_hub import snapshot_download

    snapshot_download(
        repo_id=repo,
        repo_type="model",
        local_dir=dest,
        token=token,
        allow_patterns=["ner_bert_crf_int8.onnx", "*.json"],
    )
    print(f"[ner] unduhan selesai: {repo} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
