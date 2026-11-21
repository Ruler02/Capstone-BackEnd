"""Simpan lokasi kejadian hasil pengamatan lapangan Tim FEMA.

Entitas `Location` dari NER sering kosong untuk laporan yang isinya singkat
atau kurang jelas, sehingga form Laporan Lapangan perlu kolom lokasi yang
bisa diisi manual. Nilai ini ikut dikembalikan pada riwayat laporan supaya
Pimpinan bisa melihat titik kejadian yang dilaporkan tim lapangan.

Kolom dibuat nullable supaya baris lama (tanpa lokasi) tetap valid, dan
nilai lamanya diisi dari entitas Location yang sudah ada supaya konteks
lokasi tidak hilang.

Revision ID: a1b2c3d4e5f6
Revises: c7e91a4b2d80
Create Date: 2026-11-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "c7e91a4b2d80"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    insp = sa.inspect(op.get_bind())
    return column in {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    if not _has_column("laporan_lapangan", "lokasi"):
        op.add_column(
            "laporan_lapangan",
            sa.Column("lokasi", sa.String(length=200), nullable=True),
        )

    # Isi nilai lama dari entitas Location milik laporan induk, supaya
    # laporan lapangan yang sudah ada tidak kehilangan konteks lokasi.
    op.execute(
        """
        UPDATE laporan_lapangan
        SET lokasi = (
            SELECT e.nilai_teks
            FROM penugasan p
            JOIN kasus k ON k.id_kasus = p.id_kasus
            JOIN entitas_ner e ON e.id_laporan = k.id_laporan
            WHERE p.id_penugasan = laporan_lapangan.id_penugasan
              AND e.jenis_entitas = 'Location'
            LIMIT 1
        )
        WHERE lokasi IS NULL
        """
    )


def downgrade() -> None:
    if _has_column("laporan_lapangan", "lokasi"):
        op.drop_column("laporan_lapangan", "lokasi")
