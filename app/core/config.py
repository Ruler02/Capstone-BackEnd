"""Konfigurasi terpusat: semua nilai berasal dari environment variable.

Satu tempat membaca konfigurasi membuat kode yang sama bisa jalan di laptop
(dev, model fake) maupun di server produksi (Neon, Supabase, Whisper) tanpa diubah.
"""

import logging
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("sigap.config")

# Nilai default yang TIDAK boleh dipakai di produksi. Secrets ini ada
# supaya `Settings()` tetap bisa dipakai di test tanpa env.
DEV_SECRET_KEY = "dev-secret-ganti-sebelum-produksi"

# Prefix driver SQLAlchemy. Aplikasi hanya memasang psycopg3, jadi
# `postgresql://` polos tidak bisa dipakai — SQLAlchemy akan mencari
# driver `psycopg2` yang tidak terpasang.
DEFAULT_DB_DRIVER = "postgresql+psycopg"


def normalisasi_database_url(url: str) -> str:
    """Samakan berbagai bentuk URL Postgres menjadi satu bentuk yang valid.

    Dashbor Neon dan Supabase memberi `postgresql://...`. Aplikasi memakai
    psycopg3, jadi prefix-nya harus `postgresql+psycopg://`. Kesalahan yang
    sering terjadi: menempelkan `postgresql://` dua kali sehingga username
    jadi `postgresql`. Fungsi ini membersihkan semua varian tersebut.
    """
    if not url:
        return url

    hasil = url.strip()

    # Skema Postgres bisa ditulis dengan beberapa ejaan. Semua harus
    # diarahkan ke psycopg3 karena psycopg2 tidak terpasang.
    skema_postgres = (
        "postgresql+psycopg2://",
        "postgresql+psycopg://",
        "postgresql+postgres://",
        "postgresql://",
        "postgres://",
    )

    for prefix in skema_postgres:
        if hasil.startswith(prefix):
            sisa = hasil[len(prefix) :]
            break
    else:
        # Bukan Postgres (mis. `sqlite:///...`) — biarkan apa adanya.
        return hasil

    # Buang skema Postgres yang menempel ganda. Contoh kegagalan nyata:
    # `postgresql+psycopg://postgresql://user:pass@host/db`, di mana
    # `postgresql://` hanya sisa dari URL Neon yang dipasti prefix-kan.
    while True:
        for prefix in skema_postgres:
            if sisa.startswith(prefix):
                sisa = sisa[len(prefix) :]
                break
        else:
            break

    return DEFAULT_DB_DRIVER + "://" + sisa


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SIGAP BNPB"
    app_env: str = "development"
    secret_key: str = DEV_SECRET_KEY
    access_token_expire_minutes: int = 1440

    database_url: str = "sqlite:///./sigap.db"

    asr_backend: str = "fake"
    ner_backend: str = "fake"
    ner_model_path: str = "Model-20261025T155233Z-1-001/Model"
    geocoder_backend: str = "fake"
    google_maps_api_key: str = ""

    whatsapp_provider: str = "log"
    whatsapp_api_key: str = ""

    storage_backend: str = "local"
    media_root: str = "./media"
    supabase_url: str = ""
    supabase_storage_bucket: str = "media"
    supabase_service_role_key: str = ""
    r2_account_id: str = ""
    r2_bucket: str = "sigap-media"
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""

    allowed_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def database_url_normalized(self) -> str:
        return normalisasi_database_url(self.database_url)

    def validasi_produksi(self) -> None:
        """Gagal cepat saat konfigurasi produksi tidak aman.

        Dipanggil dari `get_settings()` supaya kesalahan terlewat pada
        environment variable terlihat sebelum aplikasi melayani request.
        """
        if not self.is_production:
            return

        if not self.secret_key or self.secret_key == DEV_SECRET_KEY:
            raise RuntimeError(
                "SECRET_KEY wajib diisi dengan string acak (minimal 32 karakter) "
                "ketika APP_ENV=production."
            )
        if len(self.secret_key) < 32:
            raise RuntimeError(
                "SECRET_KEY terlalu pendek untuk produksi (minimal 32 karakter)."
            )

        if self.database_url_normalized.startswith("sqlite"):
            raise RuntimeError(
                "DATABASE_URL wajib menunjuk ke PostgreSQL (Neon) saat APP_ENV=production."
            )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validasi_produksi()
    return settings
