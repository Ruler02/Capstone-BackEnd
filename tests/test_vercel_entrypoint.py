"""Uji entrypoint Vercel dan rute yang harus bisa dijangkau.

Vercel menjalankan `api/index.py` dan mengarahkan seluruh request HTTP ke
instance FastAPI bernama `app` di sana. Modul ini diimpor di sini supaya
kontrak entrypoint tetap teruji: kalau `app` hilang atau berubah nama,
deploy Vercel akan gagal saat runtime, bukan saat build.
"""

import importlib
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_entrypoint_mengekspor_app():
    """`api.index` harus mengekspor instance FastAPI bernama `app`."""
    module = importlib.import_module("api.index")
    assert hasattr(module, "app")
    assert module.app.title == "SIGAP BNPB API"


def test_import_entrypoint_tidak_menarik_torch():
    """Import entrypoint tidak boleh menarik torch (beban bundle Vercel).

    Dicek lewat subprocess supaya benar-benar di interpreter yang bersih.
    Kalau dicek di interpreter yang sama, `tests/test_ner.py` yang menjalankan
    model asli sudah memasukkan `torch` ke `sys.modules` lebih dulu.

    `app/services/ner_bert_crf.py` meng-import torch di dalam fungsi, bukan
    di level modul, jadi backend fake tetap bisa start tanpa torch.
    """
    kode = (
        "import sys\n"
        "import api.index\n"
        "assert 'torch' not in sys.modules, 'torch ikut ter-import'\n"
        "assert 'transformers' not in sys.modules, 'transformers ikut ter-import'\n"
        "print('OK')\n"
    )
    hasil = subprocess.run(
        [sys.executable, "-c", kode],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert hasil.returncode == 0, hasil.stderr
    assert "OK" in hasil.stdout


def test_healthz_terrespond():
    """Endpoint kesehatan harus menjawab — dipakai Vercel/Render sebagai probe."""
    module = importlib.import_module("api.index")
    with TestClient(module.app) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rute_api_v1_terdaftar():
    """Prefix API tetap '/api/v1' agar frontend memakai path yang sama.

    Daftar rute dibaca dari OpenAPI schema, bukan `app.routes`: FastAPI
    0.142 membungkus router yang di-include ke dalam objek `_IncludedRouter`
    yang tidak punya atribut `path`, sehingga iterasi langsung atas
    `app.routes` tidak melihat path API.
    """
    module = importlib.import_module("api.index")
    paths = set(module.app.openapi()["paths"].keys())
    assert "/healthz" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/public/reports" in paths
    assert "/api/v1/public/map/incidents" in paths
