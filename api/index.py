"""Entrypoint untuk Vercel (Vercel Functions / Python runtime).

Vercel mencari instance FastAPI bernama `app` di `api/index.py`, lalu
menjalankan seluruh request HTTP ke sana. Aplikasi sudah memakai prefix
`/api/v1` dan `/healthz`, jadi tidak perlu rewrite tambahan.

Migrasi database TIDAK dijalankan di sini. Vercel Functions bersifat
serverless dan bisa punya banyak instance, jadi menjalankan `alembic
upgrade head` saat start berisiko menjalankan migrasi berulang.
Migrasi dijalankan manual dari mesin lokal (lihat DEPLOY.md).
"""

import os
import sys

# Pastikan root repo ada di sys.path supaya `app` (paket aplikasi) bisa
# diimpor. Vercel有时候 menjalankan fungsi dari direktori `api/`.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from app.main import app  # noqa: E402

__all__ = ["app"]
