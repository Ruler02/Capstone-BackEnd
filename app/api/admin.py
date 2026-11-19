"""Endpoint Admin sesuai flowchart verifikasi, eskalasi, dan penutupan."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import require_role
from app.models.entitas import SUMBER_MANUAL, EntitasNer
from app.models.kasus import Kasus
from app.models.laporan import Laporan
from app.models.penugasan import Penugasan
from app.models.user import User
from app.models.verifikasi_penutupan import VerifikasiPenutupan
from app.schemas.admin import (
    AdminReportDetail,
    AdminReportSummary,
    CaseOut,
    ClosureDecision,
    EscalateRequest,
    ReportPatch,
    TaskSummary,
    VerifyDecision,
)
from app.schemas.laporan import EntityOut
from app.services.closure import verify_closure
from app.services.ner import normalisasi_tipe_entitas
from app.services.pipeline import run_pipeline
from app.services.period import awal_periode_utc_naive
from app.services.report_export import build_rekap_workbook
from app.services.summary import bencana_dan_lokasi

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])
admin_only = Depends(require_role("admin"))


def _entity_out(entity: EntitasNer) -> EntityOut:
    return EntityOut(
        id_entitas=entity.id_entitas,
        jenis_entitas=entity.jenis_entitas,
        nilai_teks=entity.nilai_teks,
        latitude=entity.latitude,
        longitude=entity.longitude,
        sumber=entity.sumber,
    )


@router.get("/reports", response_model=list[AdminReportSummary], dependencies=[admin_only])
def list_reports(status: str | None = None, db: Session = Depends(get_db)):
    query = (
        select(Laporan)
        .options(selectinload(Laporan.entitas))
        .order_by(Laporan.tanggal_lapor.desc())
    )
    if status:
        query = query.where(Laporan.status_verifikasi == status)
    reports = db.scalars(query).all()
    summaries = []
    for r in reports:
        bencana, lokasi = bencana_dan_lokasi(list(r.entitas))
        summaries.append(
            AdminReportSummary(
                id_laporan=r.id_laporan,
                sumber_input=r.sumber_input,
                status_verifikasi=r.status_verifikasi,
                status_proses=r.status_proses,
                tanggal_lapor=r.tanggal_lapor,
                cuplikan=(r.konten_teks or "")[:160],
                bencana=bencana,
                lokasi=lokasi,
                phone_pelapor=r.phone_pelapor,
                nama_pelapor=r.nama_pelapor,
            )
        )
    return summaries



@router.get("/reports/export", dependencies=[admin_only])
def export_reports(
    periode: str = "semua",
    db: Session = Depends(get_db),
):
    if periode != "semua" and awal_periode_utc_naive(periode) is None:
        raise HTTPException(400, detail="Parameter periode tidak valid")
    buf, _ = build_rekap_workbook(db, periode=periode)
    nama = "rekap-laporan-" + periode + ".xlsx"
    disposition = 'attachment; filename="' + nama + '"'
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": disposition},
    )


@router.get("/reports/{id_laporan}", response_model=AdminReportDetail, dependencies=[admin_only])
def get_report(id_laporan: str, db: Session = Depends(get_db)):
    report = db.get(Laporan, id_laporan)
    if report is None:
        raise HTTPException(404, detail="Laporan tidak ditemukan")
    return AdminReportDetail(
        id_laporan=report.id_laporan,
        sumber_input=report.sumber_input,
        status_verifikasi=report.status_verifikasi,
        status_proses=report.status_proses,
        tanggal_lapor=report.tanggal_lapor,
        cuplikan=(report.konten_teks or "")[:160],
        konten_teks=report.konten_teks,
        phone_pelapor=report.phone_pelapor,
        nama_pelapor=report.nama_pelapor,
        pesan_gagal=report.pesan_gagal,
        entitas=[_entity_out(e) for e in report.entitas],
    )


@router.patch("/reports/{id_laporan}", response_model=AdminReportDetail, dependencies=[admin_only])
def edit_report(
    id_laporan: str,
    body: ReportPatch,
    db: Session = Depends(get_db),
):
    """Edit manual atas laporan: teks, identitas pelapor, dan entitas.

    Daftar `body.entitas` diperlakukan sebagai kondisi akhir. Entitas yang
    tidak ada di daftar dihapus, entitas lama diperbarui, dan entitas dengan
    `id_entitas` null ditambahkan sebagai entitas baru. Tipe entitas bebas;
    Admin boleh memakai tipe di luar Date/Location/Disaster.
    """
    report = db.get(Laporan, id_laporan)
    if report is None:
        raise HTTPException(404, detail="Laporan tidak ditemukan")
    if body.konten_teks is not None:
        report.konten_teks = body.konten_teks
    if body.nama_pelapor is not None:
        report.nama_pelapor = body.nama_pelapor.strip() or None
    if body.phone_pelapor is not None:
        report.phone_pelapor = body.phone_pelapor.strip() or None

    if body.entitas is not None:
        entitas_lama = db.scalars(
            select(EntitasNer).where(EntitasNer.id_laporan == id_laporan)
        ).all()
        peta_lama = {e.id_entitas: e for e in entitas_lama}

        id_tersimpan = set()
        for incoming in body.entitas:
            jenis = normalisasi_tipe_entitas(incoming.jenis_entitas)
            if not jenis:
                raise HTTPException(400, detail="Tipe entitas tidak boleh kosong")
            nilai = (incoming.nilai_teks or "").strip()

            if incoming.id_entitas is None:
                entitas = EntitasNer(
                    id_laporan=id_laporan,
                    jenis_entitas=jenis,
                    nilai_teks=nilai,
                    latitude=incoming.latitude,
                    longitude=incoming.longitude,
                    sumber=SUMBER_MANUAL,
                )
                db.add(entitas)
                db.flush()
                id_tersimpan.add(entitas.id_entitas)
                continue

            existing = peta_lama.get(incoming.id_entitas)
            if existing is None:
                raise HTTPException(
                    404, detail="Entitas tidak ditemukan di laporan ini"
                )
            existing.jenis_entitas = jenis
            existing.nilai_teks = nilai
            existing.latitude = incoming.latitude
            existing.longitude = incoming.longitude
            # Entitas yang disentuh Admin dianggap sudah dikoreksi manusia.
            existing.sumber = SUMBER_MANUAL
            id_tersimpan.add(existing.id_entitas)

        # Entitas yang tidak lagi ada di daftar dihapus.
        for entitas in entitas_lama:
            if entitas.id_entitas not in id_tersimpan:
                db.delete(entitas)

    db.commit()
    return get_report(id_laporan, db)


@router.post("/reports/{id_laporan}/verify", dependencies=[admin_only])
def verify_report(
    id_laporan: str,
    body: VerifyDecision,
    admin: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Verifikasi laporan.

    Kelengkapan entitas NER tidak menentukan validitas — yang menentukan
    adalah keputusan Admin. Laporan tanpa lokasi tetap boleh diverifikasi;
    pemanggil diberi peringatan lewat `peringatan`.
    """
    report = db.get(Laporan, id_laporan)
    if report is None:
        raise HTTPException(404, detail="Laporan tidak ditemukan")
    if report.status_verifikasi not in ("menunggu_verifikasi", "perlu_review"):
        raise HTTPException(409, detail="Laporan sudah diproses sebelumnya")
    report.status_verifikasi = "terverifikasi" if body.keputusan == "verified" else "ditolak"
    report.id_admin_verifikator = admin.id_user
    db.commit()

    peringatan = None
    if body.keputusan == "verified":
        _, lokasi = bencana_dan_lokasi(list(report.entitas))
        if not lokasi:
            peringatan = (
                "Laporan diverifikasi tanpa lokasi. Lokasi wajib diisi sebelum "
                "lapisan eskalasi ke Kasus."
            )
    return {
        "id_laporan": id_laporan,
        "status_verifikasi": report.status_verifikasi,
        "peringatan": peringatan,
    }


@router.post("/reports/{id_laporan}/reprocess", dependencies=[admin_only])
def reprocess_report(id_laporan: str, db: Session = Depends(get_db)):
    if db.get(Laporan, id_laporan) is None:
        raise HTTPException(404, detail="Laporan tidak ditemukan")
    run_pipeline(db, id_laporan)
    return {"id_laporan": id_laporan, "status_proses": "selesai"}


@router.get("/cases", response_model=list[CaseOut], dependencies=[admin_only])
def list_cases(db: Session = Depends(get_db)) -> list[CaseOut]:
    cases = db.scalars(
        select(Kasus)
        .options(
            selectinload(Kasus.laporan).selectinload(Laporan.entitas),
            selectinload(Kasus.penugasan).selectinload(Penugasan.units),
        )
        .order_by(Kasus.tanggal_eskalasi.desc())
    ).all()

    results = []
    for case in cases:
        bencana, lokasi = bencana_dan_lokasi(list(case.laporan.entitas))
        penugasan = case.penugasan
        penutupan_status = None
        unit_ids = []
        if penugasan:
            verifikasi = db.scalars(
                select(VerifikasiPenutupan).where(
                    VerifikasiPenutupan.id_penugasan == penugasan.id_penugasan
                )
            ).first()
            penutupan_status = verifikasi.status_verifikasi if verifikasi else None
            unit_ids = [u.id_bpbd for u in penugasan.units]

        unit_names = {}
        if unit_ids:
            for user in db.scalars(
                select(User).where(User.id_user.in_(unit_ids))
            ):
                unit_names[user.id_user] = user.nama

        results.append(
            CaseOut(
                id_kasus=case.id_kasus,
                id_laporan=case.id_laporan,
                tingkat_urgensi=case.tingkat_urgensi,
                status_kasus=case.status_kasus,
                tanggal_eskalasi=case.tanggal_eskalasi,
                bencana=bencana,
                lokasi=lokasi,
                status_verifikasi=case.laporan.status_verifikasi,
                id_penugasan=penugasan.id_penugasan if penugasan else None,
                units=[
                    {"id_bpbd": u.id_bpbd, "status_tugas": u.status_tugas}
                    for u in (penugasan.units if penugasan else [])
                ],
                penutupan_status=penutupan_status,
                nama_unit=", ".join(unit_names.values()),
            )
        )
    return results


@router.post("/cases", response_model=CaseOut, dependencies=[admin_only])
def escalate_case(
    body: EscalateRequest,
    admin: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    report = db.get(Laporan, body.id_laporan)
    if report is None:
        raise HTTPException(404, detail="Laporan tidak ditemukan")
    if report.status_verifikasi != "terverifikasi":
        raise HTTPException(409, detail="Hanya laporan terverifikasi yang dapat dieskalasi")
    if report.kasus is not None:
        raise HTTPException(409, detail="Laporan sudah menjadi kasus")

    # Eskalasi boleh mewajibkan lokasi: tim FEMA perlu titik acuan untuk
    # bergerak. Verifikasi tetap boleh tanpa lokasi, tapi tidak bisa naik
    # ke Kasus.
    _, lokasi = bencana_dan_lokasi(list(report.entitas))
    if not lokasi:
        raise HTTPException(
            400,
            detail=(
                "Lokasi belum diisi. Lengkapi lokasi laporan sebelum "
                "dieskalasi menjadi kasus."
            ),
        )

    case = Kasus(
        id_laporan=report.id_laporan,
        tingkat_urgensi=body.tingkat_urgensi,
        id_admin_eskalasi=admin.id_user,
        status_kasus="menunggu_penugasan",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.get("/tasks", response_model=list[TaskSummary], dependencies=[admin_only])
def list_tasks(db: Session = Depends(get_db)):
    tasks = db.scalars(
        select(Penugasan).options(selectinload(Penugasan.units))
    ).all()
    summaries = []
    for t in tasks:
        entities = db.scalars(
            select(EntitasNer).where(
                EntitasNer.id_laporan == t.kasus.id_laporan
            )
        ).all()
        bencana, lokasi = bencana_dan_lokasi(list(entities))
        summaries.append(
            TaskSummary(
                id_penugasan=t.id_penugasan,
                id_kasus=t.id_kasus,
                instruksi=t.instruksi,
                status_kasus=t.kasus.status_kasus,
                units=[
                    {"id_bpbd": u.id_bpbd, "status_tugas": u.status_tugas}
                    for u in t.units
                ],
                bencana=bencana,
                lokasi=lokasi,
            )
        )
    return summaries


@router.post("/tasks/{id_penugasan}/verify-closure", dependencies=[admin_only])
def close_task(
    id_penugasan: int,
    body: ClosureDecision,
    admin: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    result = verify_closure(db, id_penugasan, admin, body.keputusan, body.catatan)
    return {"id_verifikasi": result.id_verifikasi, "status_verifikasi": result.status_verifikasi}
