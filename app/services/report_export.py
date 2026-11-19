"""Bangun berkas Excel rekap laporan untuk Admin dan Pimpinan."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.kasus import Kasus
from app.models.laporan import Laporan
from app.models.penugasan import Penugasan
from app.models.user import User
from app.models.verifikasi_penutupan import VerifikasiPenutupan
from app.services.period import awal_periode_utc_naive
from app.services.summary import bencana_dan_lokasi

WIB = ZoneInfo("Asia/Jakarta")

HEADERS = [
    "ID Laporan",
    "Tanggal Laporan (WIB)",
    "Nama Pelapor",
    "Kontak",
    "Jenis Bencana",
    "Lokasi",
    "Status Verifikasi",
    "Status Kasus",
    "Unit BPBD Ditugaskan",
    "Status Tugas",
    "Tanggal Penutupan (WIB)",
]


def netral_formula_excel(nilai: object) -> str:
    """Cegah formula injection pada sel yang berisi input publik."""
    if nilai is None:
        return ""
    teks = str(nilai)
    if not teks:
        return teks
    if teks[0] in "=+-@":
        return "'" + teks
    return teks


def _ke_wib(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")


def _format_units(units: list, db: Session) -> tuple[str, str]:
    if not units:
        return "", ""
    ids = [u.id_bpbd for u in units]
    users = {
        u.id_user: u
        for u in db.scalars(select(User).where(User.id_user.in_(ids))).all()
    }
    nama_unit = ", ".join(
        (users[i].instansi_daerah or users[i].nama) for i in ids if i in users
    )
    status_tugas = ", ".join(u.status_tugas for u in units)
    return nama_unit, status_tugas


def _tanggal_penutupan(db: Session, id_penugasan: int | None) -> str:
    if id_penugasan is None:
        return ""
    row = db.scalar(
        select(VerifikasiPenutupan)
        .where(VerifikasiPenutupan.id_penugasan == id_penugasan)
        .where(VerifikasiPenutupan.status_verifikasi == "disetujui")
        .order_by(VerifikasiPenutupan.tanggal_verifikasi.desc())
    )
    if row is None:
        return ""
    return _ke_wib(row.tanggal_verifikasi)


def query_laporan(db: Session, periode: str) -> list[Laporan]:
    period_start = awal_periode_utc_naive(periode)
    q = (
        select(Laporan)
        .options(
            selectinload(Laporan.entitas),
            selectinload(Laporan.kasus)
            .selectinload(Kasus.penugasan)
            .selectinload(Penugasan.units),
        )
        .order_by(Laporan.tanggal_lapor.desc())
    )
    if period_start is not None:
        q = q.where(Laporan.tanggal_lapor >= period_start)
    return list(db.scalars(q).all())


def build_rekap_workbook(db: Session, *, periode: str) -> tuple[BytesIO, int]:
    """Kembalikan (buffer xlsx, jumlah baris data)."""
    laporan_list = query_laporan(db, periode)

    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Laporan"

    for col, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)

    row_idx = 2
    counter_bencana: Counter[str] = Counter()
    counter_status: Counter[str] = Counter()

    for lap in laporan_list:
        bencana, lokasi = bencana_dan_lokasi(list(lap.entitas))
        kasus = lap.kasus
        status_kasus = kasus.status_kasus if kasus else ""
        penugasan = kasus.penugasan if kasus else None
        units = penugasan.units if penugasan else []
        nama_unit, status_tugas = _format_units(units, db)
        tgl_penutupan = _tanggal_penutupan(
            db, penugasan.id_penugasan if penugasan else None
        )

        counter_bencana[bencana or "(kosong)"] += 1
        counter_status[lap.status_verifikasi or "(kosong)"] += 1

        values = [
            netral_formula_excel(lap.id_laporan),
            _ke_wib(lap.tanggal_lapor),
            netral_formula_excel(lap.nama_pelapor or ""),
            netral_formula_excel(lap.phone_pelapor or ""),
            netral_formula_excel(bencana),
            netral_formula_excel(lokasi),
            netral_formula_excel(lap.status_verifikasi),
            netral_formula_excel(status_kasus),
            netral_formula_excel(nama_unit),
            netral_formula_excel(status_tugas),
            tgl_penutupan,
        ]
        for col, val in enumerate(values, start=1):
            ws.cell(row=row_idx, column=col, value=val)
        row_idx += 1

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{max(1, row_idx - 1)}"

    for col in range(1, len(HEADERS) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 18

    ws2 = wb.create_sheet("Ringkasan")
    ws2["A1"] = "Periode filter"
    ws2["B1"] = periode
    ws2["A2"] = "Catatan waktu"
    ws2["B2"] = "Kolom tanggal di sheet Rekap menggunakan zona WIB (Asia/Jakarta)."

    ws2["A4"] = "Jenis bencana"
    ws2["B4"] = "Jumlah"
    ws2["A4"].font = ws2["B4"].font = Font(bold=True)
    r = 5
    for jenis, jumlah in sorted(counter_bencana.items()):
        ws2.cell(row=r, column=1, value=jenis)
        ws2.cell(row=r, column=2, value=jumlah)
        r += 1

    r += 1
    ws2.cell(row=r, column=1, value="Status verifikasi").font = Font(bold=True)
    ws2.cell(row=r, column=2, value="Jumlah").font = Font(bold=True)
    r += 1
    for status, jumlah in sorted(counter_status.items()):
        ws2.cell(row=r, column=1, value=status)
        ws2.cell(row=r, column=2, value=jumlah)
        r += 1

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf, max(0, row_idx - 2)
