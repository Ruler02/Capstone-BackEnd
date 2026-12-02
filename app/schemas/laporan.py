"""Skema API untuk laporan dan entitas NER."""

from datetime import datetime

from pydantic import BaseModel, Field


class EntityOut(BaseModel):
    id_entitas: int
    jenis_entitas: str
    nilai_teks: str
    latitude: float | None = None
    longitude: float | None = None
    posisi: tuple[int, int] = (0, 0)
    sumber: str = "ner"

    model_config = {"from_attributes": True}


class EntityIn(BaseModel):
    """Entitas yang dikirim Admin saat mengedit laporan.

    `id_entitas` boleh null untuk entitas baru. `sumber` menentukan apakah
    entitas itu hasil NER atau diisi manusia.
    """

    id_entitas: int | None = None
    jenis_entitas: str = Field(min_length=1, max_length=50)
    nilai_teks: str = Field(default="", max_length=300)
    latitude: float | None = None
    longitude: float | None = None
    sumber: str = Field(default="manual", pattern="^(ner|manual)$")

    model_config = {"from_attributes": True}


class ReportCreate(BaseModel):
    konten_teks: str | None = None
    phone_pelapor: str | None = Field(default=None, description="Nomor WhatsApp pelapor")
    nama_pelapor: str | None = Field(default=None, description="Nama lengkap pelapor")


class ReportAccepted(BaseModel):
    id_laporan: str
    status: str
    detail: str


class ReportStatus(BaseModel):
    id_laporan: str
    status_verifikasi: str
    status_proses: str
    pesan_gagal: str | None = None


class ReportDetail(BaseModel):
    id_laporan: str
    sumber_input: str
    konten_teks: str | None
    status_verifikasi: str
    status_proses: str
    tanggal_lapor: datetime
    nama_pelapor: str | None = None
    phone_pelapor: str | None = None
    entitas: list[EntityOut]


class MapPoint(BaseModel):
    id_laporan: str
    jenis_entitas: str
    nilai_teks: str
    latitude: float
    longitude: float
    tanggal_lapor: datetime
    bencana: str = ""
    status_kasus: str | None = None
