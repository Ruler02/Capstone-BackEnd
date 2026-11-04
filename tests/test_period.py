from datetime import datetime, timezone

import pytest

from app.services.period import awal_periode_utc_naive


@pytest.mark.parametrize(
    ("periode", "expected"),
    [
        ("hari_ini", datetime(2026, 10, 29, 17, 0)),
        ("minggu_ini", datetime(2026, 10, 25, 17, 0)),
        ("bulan_ini", datetime(2026, 9, 30, 17, 0)),
        ("tahun_ini", datetime(2025, 12, 31, 17, 0)),
    ],
)
def test_awal_periode_menggunakan_kalender_wib(periode, expected):
    """Awal hari/periode kalender Jakarta dikembalikan sebagai UTC-naive."""
    sekarang = datetime(2026, 10, 30, 0, 30, tzinfo=timezone.utc)
    assert awal_periode_utc_naive(periode, sekarang=sekarang) == expected


def test_awal_periode_naive_dianggap_utc():
    """Datetime naive mengikuti kontrak database yang menyimpan UTC-naive."""
    sekarang = datetime(2026, 10, 30, 0, 30)
    assert awal_periode_utc_naive("hari_ini", sekarang=sekarang) == datetime(
        2026, 10, 29, 17, 0
    )


@pytest.mark.parametrize("periode", ["semua", "tidak_dikenal", ""])
def test_periode_semua_atau_tidak_dikenal_tidak_mengubah_query(periode):
    assert awal_periode_utc_naive(periode) is None
