"""Ekspor rekap laporan ke Excel."""

from datetime import datetime, timezone

import pytest
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.entitas import EntitasNer
from app.models.laporan import Laporan
from app.services.report_export import build_rekap_workbook, netral_formula_excel
from tests.conftest import auth_header, create_user


def test_netral_formula_excel():
    assert netral_formula_excel("=SUM(1)") == "'=SUM(1)"
    assert netral_formula_excel("+evil") == "'+evil"
    assert netral_formula_excel("normal") == "normal"


def test_export_kosong_tetap_valid(db_session: Session):
    buf, jumlah = build_rekap_workbook(db_session, periode="semua")
    assert jumlah == 0
    wb = load_workbook(buf)
    assert "Rekap Laporan" in wb.sheetnames
    assert "Ringkasan" in wb.sheetnames
    ws = wb["Rekap Laporan"]
    assert ws["A1"].value == "ID Laporan"


def test_export_satu_baris(db_session: Session):
    lap = Laporan(
        id_laporan="LPR-TEST01",
        sumber_input="teks",
        konten_teks="Banjir",
        status_verifikasi="menunggu_verifikasi",
        tanggal_lapor=datetime.now(timezone.utc).replace(tzinfo=None),
        nama_pelapor="=Pelapor",
        phone_pelapor="08123",
    )
    db_session.add(lap)
    db_session.flush()
    db_session.add(
        EntitasNer(
            id_laporan=lap.id_laporan,
            jenis_entitas="Disaster",
            nilai_teks="banjir",
        )
    )
    db_session.commit()

    buf, jumlah = build_rekap_workbook(db_session, periode="semua")
    assert jumlah == 1
    wb = load_workbook(buf)
    ws = wb["Rekap Laporan"]
    assert ws["A2"].value == "LPR-TEST01"
    assert ws["C2"].value == "'=Pelapor"


def test_export_admin_200(client, db_session, admin_user):
    headers = auth_header(client, admin_user.email)
    response = client.get("/api/v1/admin/reports/export?periode=semua", headers=headers)
    assert response.status_code == 200
    assert "spreadsheetml" in response.headers["content-type"]


def test_export_bpbd_403(client, bpbd_user):
    headers = auth_header(client, bpbd_user.email)
    response = client.get("/api/v1/admin/reports/export?periode=semua", headers=headers)
    assert response.status_code == 403


def test_export_pimpinan_200(client, pimpinan_user):
    headers = auth_header(client, pimpinan_user.email)
    response = client.get("/api/v1/pimpinan/reports/export?periode=semua", headers=headers)
    assert response.status_code == 200
