"""Uji konfigurasi: normalisasi DATABASE_URL dan guard produksi."""

import pytest

from app.core.config import (
    DEV_SECRET_KEY,
    Settings,
    normalisasi_database_url,
)


@pytest.mark.parametrize(
    ("masuk", "harapan"),
    [
        (
            "postgresql+psycopg://u:p@h.neon.tech/neondb?sslmode=require",
            "postgresql+psycopg://u:p@h.neon.tech/neondb?sslmode=require",
        ),
        (
            "postgresql://u:p@h.neon.tech/neondb?sslmode=require",
            "postgresql+psycopg://u:p@h.neon.tech/neondb?sslmode=require",
        ),
        (
            "postgres://u:p@h.neon.tech/neondb",
            "postgresql+psycopg://u:p@h.neon.tech/neondb",
        ),
        (
            "postgresql+psycopg2://u:p@h.neon.tech/neondb",
            "postgresql+psycopg://u:p@h.neon.tech/neondb",
        ),
        (
            "postgresql+psycopg://postgresql://u:p@h.neon.tech/neondb",
            "postgresql+psycopg://u:p@h.neon.tech/neondb",
        ),
        (
            "sqlite:///./sigap.db",
            "sqlite:///./sigap.db",
        ),
    ],
)
def test_normalisasi_database_url(masuk, harapan):
    """Semua varian URL Postgres dinormalkan ke driver psycopg3."""
    assert normalisasi_database_url(masuk) == harapan


def test_produksi_menolak_secret_key_default():
    settings = Settings(_env_file=None, app_env="production", secret_key=DEV_SECRET_KEY)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        settings.validasi_produksi()


def test_produksi_menolak_secret_key_pendek():
    settings = Settings(_env_file=None, app_env="production", secret_key="pendek")
    with pytest.raises(RuntimeError, match="terlalu pendek"):
        settings.validasi_produksi()


def test_produksi_menolak_sqlite():
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="x" * 40,
        database_url="sqlite:///./sigap.db",
    )
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        settings.validasi_produksi()


def test_produksi_menerima_konfigurasi_lengkap():
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="x" * 40,
        database_url="postgresql://u:p@h.neon.tech/neondb?sslmode=require",
    )
    settings.validasi_produksi()
    assert settings.database_url_normalized.startswith("postgresql+psycopg://")


def test_development_tidak_menolak_konfigurasi_default():
    settings = Settings(_env_file=None, app_env="development")
    settings.validasi_produksi()
