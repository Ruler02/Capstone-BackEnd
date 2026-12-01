"""Alembic environment untuk membaca metadata sembilan model SIGAP."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings, normalisasi_database_url
from app.core.database import Base
from app import models  # noqa: F401

config = context.config

# URL dari konfigurasi (alembic.ini, atau yang di-set pemanggil seperti
# test migrasi) didahulukan. Kalau tidak ada, ambil dari settings aplikasi.
# Tanpa ini, `config.set_main_option` selalu menimpa URL pilihan pemanggil
# dan test migrasi tidak bisa mengarahkan ke database sementara.
if not config.get_main_option("sqlalchemy.url"):
    # Di Railway, `DATABASE_URL` sering sudah ada env; jangan panggil
    # `validasi_produksi()` hanya untuk membaca URL migrasi.
    raw = os.environ.get("DATABASE_URL", "").strip()
    if raw:
        database_url = normalisasi_database_url(raw)
    else:
        database_url = normalisasi_database_url(get_settings().database_url)
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

database_url = config.get_main_option("sqlalchemy.url")

if config.config_file_name:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
