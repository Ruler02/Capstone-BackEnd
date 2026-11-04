"""Rentang tanggal untuk filter periode kalender aplikasi.

Periode dihitung berdasarkan kalender WIB (Asia/Jakarta), lalu batas awal
adalah timestamp UTC-naive untuk dibandingkan dengan kolom DateTime SQLAlchemy
yang disimpan tanpa timezone.
"""

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")
PERIODE_VALID = {"hari_ini", "minggu_ini", "bulan_ini", "tahun_ini"}


def awal_periode_utc_naive(
    periode: str, *, sekarang: datetime | None = None
) -> datetime | None:
    """Kembalikan batas awal periode sebagai UTC-naive, atau None untuk semua.

    `sekarang` dapat diberikan untuk test deterministik. Jika tidak ada,
    waktu saat ini diambil dari UTC lalu dikonversi ke kalender WIB.
    """
    if periode not in PERIODE_VALID:
        return None

    now = sekarang or datetime.now(timezone.utc)
    if now.tzinfo is None:
        # Timestamp-naive dari aplikasi dianggap UTC, sesuai PostgreSQL Neon.
        now = now.replace(tzinfo=timezone.utc)

    local_now = now.astimezone(WIB)
    local_date = local_now.date()

    if periode == "hari_ini":
        start_date = local_date
    elif periode == "minggu_ini":
        start_date = local_date.fromordinal(local_date.toordinal() - local_date.weekday())
    elif periode == "bulan_ini":
        start_date = local_date.replace(day=1)
    else:  # tahun_ini
        start_date = local_date.replace(month=1, day=1)

    local_start = datetime.combine(start_date, time.min, tzinfo=WIB)
    return local_start.astimezone(timezone.utc).replace(tzinfo=None)
