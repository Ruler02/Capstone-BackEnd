"""Seed akun demo untuk development.

Production sebaiknya mengganti password setelah deploy dan tidak memakai akun
contoh ini untuk data nyata. Tidak ada endpoint registrasi publik sesuai proposal.
"""

from sqlalchemy import select

from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models import User


LEGACY_EMAIL_MAP = {
    "bpbd.surabaya@sigap.id": "tim.surabaya@sigap.id",
    "bpbd.malang@sigap.id": "tim.malang@sigap.id",
    "bpbd.sidoarjo@sigap.id": "tim.sidoarjo@sigap.id",
    "bpbd.mojokerto@sigap.id": "tim.mojokerto@sigap.id",
}

DEMO_NAME_MAP = {
    "Admin BNPB": "Admin Sistem",
    "Pimpinan BNPB": "Pimpinan Pusat",
    "Tim BPBD Surabaya": "Tim Daerah Surabaya",
    "Tim BPBD Malang": "Tim Daerah Malang",
    "Tim BPBD Sidoarjo": "Tim Daerah Sidoarjo",
    "Tim BPBD Mojokerto": "Tim Daerah Mojokerto",
}

INSTANSI_MAP = {
    "BPBD Surabaya": "Daerah Surabaya",
    "BPBD Malang": "Daerah Malang",
    "BPBD Sidoarjo": "Daerah Sidoarjo",
    "BPBD Mojokerto": "Daerah Mojokerto",
}

DEMO_USERS = [
    {"nama": "Admin Sistem", "email": "admin@sigap.id", "role": "admin", "instansi_daerah": None},
    {"nama": "Pimpinan Pusat", "email": "pimpinan@sigap.id", "role": "pimpinan", "instansi_daerah": None},
    {"nama": "Tim Daerah Surabaya", "email": "tim.surabaya@sigap.id", "role": "bpbd", "instansi_daerah": "Daerah Surabaya"},
    {"nama": "Tim Daerah Malang", "email": "tim.malang@sigap.id", "role": "bpbd", "instansi_daerah": "Daerah Malang"},
    {"nama": "Tim Daerah Sidoarjo", "email": "tim.sidoarjo@sigap.id", "role": "bpbd", "instansi_daerah": "Daerah Sidoarjo"},
    {"nama": "Tim Daerah Mojokerto", "email": "tim.mojokerto@sigap.id", "role": "bpbd", "instansi_daerah": "Daerah Mojokerto"},
]


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for old_email, new_email in LEGACY_EMAIL_MAP.items():
            user = db.scalar(select(User).where(User.email == old_email))
            if user is not None:
                user.email = new_email
        for user in db.scalars(select(User)).all():
            if user.nama in DEMO_NAME_MAP:
                user.nama = DEMO_NAME_MAP[user.nama]
            if user.instansi_daerah in INSTANSI_MAP:
                user.instansi_daerah = INSTANSI_MAP[user.instansi_daerah]
        # Wajib flush sebelum cek email: rename bpbd.* → tim.* belum terlihat
        # oleh `scalar(select...)` tanpa flush, sehingga insert ganda ke ix_users_email.
        db.flush()
        for data in DEMO_USERS:
            if db.scalar(select(User).where(User.email == data["email"])) is None:
                db.add(User(**data, password_hash=hash_password("ubah-password-ini")))
        db.commit()
    print("Seed akun SIGAP selesai. Password demo: ubah-password-ini")


if __name__ == "__main__":
    seed()
