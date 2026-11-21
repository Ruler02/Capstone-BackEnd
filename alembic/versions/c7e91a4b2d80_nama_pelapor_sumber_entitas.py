"""nama pelapor, sumber entitas, dan tipe entitas dinamis

Revision ID: c7e91a4b2d80
Revises: 925b4dc5ea17
Create Date: 2026-11-11

Tiga perubahan yang saling terkait:

1. `laporan.nama_pelapor` — kolom nama pelapor belum pernah ada. Form publik
   sudah punya field "Nama Lengkap Pelapor", tapi field itu tidak pernah
   dikirim ke backend, sehingga kolom "nama pelapor" di UI selalu
   menampilkan nomor kontak.

2. `entitas_ner.sumber` — menandai entitas berasal dari mesin ("ner") atau
   diisi/diedit manusia ("manual").

3. `entitas_ner.jenis_entitas` — kolom ini sudah berupa VARCHAR, bukan enum,
   jadi tipe entitas sebenarnya bebas sejak awal. Yang membatasi hanya
   filter di kode. Kolom dilebarkan dari VARCHAR(20) ke VARCHAR(50) supaya
   label NER yang panjang tidak terpotong.

SQLite tidak mendukung `ALTER COLUMN ... TYPE`, jadi di SQLite tabel
dibuat ulang dengan menyalin data. Semua kolom nullable/default tetap sama,
dan data lama tidak dihapus.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c7e91a4b2d80"
down_revision: Union[str, None] = "925b4dc5ea17"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _has_column(table: str, column: str) -> bool:
    insp = sa.inspect(op.get_bind())
    names = {c["name"] for c in insp.get_columns(table)}
    return column in names


def _jenis_entitas_max_len() -> int | None:
    """Panjang VARCHAR pada jenis_entitas; None jika kolom tidak ada."""
    insp = sa.inspect(op.get_bind())
    for col in insp.get_columns("entitas_ner"):
        if col["name"] != "jenis_entitas":
            continue
        col_type = col["type"]
        length = getattr(col_type, "length", None)
        if length is not None:
            return int(length)
        # SQLite PRAGMA sering dilaporkan sebagai string "VARCHAR(20)".
        import re

        m = re.search(r"\((\d+)\)", str(col_type))
        return int(m.group(1)) if m else None
    return None


def upgrade() -> None:
    if not _has_column("laporan", "nama_pelapor"):
        op.add_column(
            "laporan",
            sa.Column("nama_pelapor", sa.String(length=120), nullable=True),
        )
    if not _has_column("entitas_ner", "sumber"):
        op.add_column(
            "entitas_ner",
            sa.Column(
                "sumber",
                sa.String(length=10),
                nullable=False,
                server_default="ner",
            ),
        )

    need_widen = (_jenis_entitas_max_len() or 50) <= 20

    if _is_sqlite() and need_widen:
        # SQLite tidak bisa mengubah tipe kolom. Tabel dibuat ulang dengan
        # tipe baru, data lama disalin utuh.
        op.execute(
            """
            CREATE TABLE entitas_ner_new (
                id_entitas INTEGER NOT NULL,
                id_laporan VARCHAR(16) NOT NULL,
                jenis_entitas VARCHAR(50) NOT NULL,
                nilai_teks VARCHAR(300) NOT NULL,
                latitude FLOAT,
                longitude FLOAT,
                sumber VARCHAR(10) NOT NULL DEFAULT 'ner',
                PRIMARY KEY (id_entitas),
                FOREIGN KEY(id_laporan) REFERENCES laporan (id_laporan)
            )
            """
        )
        op.execute(
            """
            INSERT INTO entitas_ner_new (
                id_entitas, id_laporan, jenis_entitas, nilai_teks,
                latitude, longitude, sumber
            )
            SELECT
                id_entitas, id_laporan, jenis_entitas, nilai_teks,
                latitude, longitude, 'ner'
            FROM entitas_ner
            """
        )
        op.execute("DROP TABLE entitas_ner")
        op.execute("ALTER TABLE entitas_ner_new RENAME TO entitas_ner")
        op.execute(
            "CREATE INDEX ix_entitas_ner_id_laporan ON entitas_ner (id_laporan)"
        )
    elif need_widen:
        op.alter_column(
            "entitas_ner",
            "jenis_entitas",
            type_=sa.String(length=50),
            existing_type=sa.String(length=20),
            existing_nullable=False,
        )


def downgrade() -> None:
    if _is_sqlite():
        op.execute(
            """
            CREATE TABLE entitas_ner_old (
                id_entitas INTEGER NOT NULL,
                id_laporan VARCHAR(16) NOT NULL,
                jenis_entitas VARCHAR(20) NOT NULL,
                nilai_teks VARCHAR(300) NOT NULL,
                latitude FLOAT,
                longitude FLOAT,
                sumber VARCHAR(10) NOT NULL DEFAULT 'ner',
                PRIMARY KEY (id_entitas),
                FOREIGN KEY(id_laporan) REFERENCES laporan (id_laporan)
            )
            """
        )
        op.execute(
            """
            INSERT INTO entitas_ner_old (
                id_entitas, id_laporan, jenis_entitas, nilai_teks,
                latitude, longitude, sumber
            )
            SELECT
                id_entitas, id_laporan, jenis_entitas, nilai_teks,
                latitude, longitude, sumber
            FROM entitas_ner
            """
        )
        op.execute("DROP TABLE entitas_ner")
        op.execute("ALTER TABLE entitas_ner_old RENAME TO entitas_ner")
        op.execute(
            "CREATE INDEX ix_entitas_ner_id_laporan ON entitas_ner (id_laporan)"
        )
    else:
        op.alter_column(
            "entitas_ner",
            "jenis_entitas",
            type_=sa.String(length=20),
            existing_type=sa.String(length=50),
            existing_nullable=False,
        )
    op.drop_column("entitas_ner", "sumber")
    op.drop_column("laporan", "nama_pelapor")
