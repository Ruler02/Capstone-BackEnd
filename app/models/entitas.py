"""Hasil ekstraksi NER per laporan. Satu laporan bisa punya banyak entitas.

`jenis_entitas` menyimpan label apa pun yang dikeluarkan model NER — bukan
hanya empat kategori proposal. Model BERT-CRF milik tim punya label sendiri,
dan menambah label baru tidak boleh memerlukan migrasi database.

`sumber` menandai asal entitas:
- `ner`    — diekstraksi otomatis oleh model
- `manual` — diisi atau dikoreksi manusia (Admin), atau berasal dari isian
             manual pelapor pada form publik

`latitude`/`longitude` terisi hanya untuk Location setelah geocoding.
"""

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

SUMBER_NER = "ner"
SUMBER_MANUAL = "manual"


class EntitasNer(Base):
    __tablename__ = "entitas_ner"

    id_entitas: Mapped[int] = mapped_column(primary_key=True)
    id_laporan: Mapped[str] = mapped_column(ForeignKey("laporan.id_laporan"), index=True)
    jenis_entitas: Mapped[str] = mapped_column(String(50))
    nilai_teks: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float, default=None)
    longitude: Mapped[float | None] = mapped_column(Float, default=None)
    sumber: Mapped[str] = mapped_column(String(10), default=SUMBER_NER)

    laporan = relationship("Laporan", back_populates="entitas")
