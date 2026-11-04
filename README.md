---
title: SIGAP BNPB API
emoji: 🌊
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# SIGAP BNPB Backend

Backend FastAPI untuk **Sistem Ekstraksi Entitas Audio Berita Bencana Alam** pada Capstone Project Sistem Informasi UNESA.

## Cakupan sesuai proposal

Backend ini mengikuti alur yang ada di proposal dan rancangan sistem:

```text
Pelapor (teks/audio)
  → audio preprocessing + Whisper ASR (jika audio)
  → text preprocessing
  → NER (Person, Date, Location, Disaster)
  → ID laporan + notifikasi WhatsApp
  → Admin verifikasi/edit
  → Admin eskalasi menjadi Kasus
  → Pimpinan memberi Penugasan
  → Tim BPBD update status + laporan/foto lapangan
  → Admin verifikasi penutupan
  → Dashboard monitoring + Peta Kejadian
```

Aplikasi memiliki **8 tabel domain persis seperti ERD**: `users`, `laporan`, `entitas_ner`, `kasus`, `penugasan`, `penugasan_unit`, `laporan_lapangan`, `verifikasi_penutupan`. `alembic_version` adalah tabel internal migrasi, bukan tabel domain.

## Menjalankan lokal

Gunakan Python 3.11+ (disarankan Python 3.13 stabil), bukan Python beta.

```bash
py -3.13 -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements-dev.txt
copy .env.example .env
.venv\\Scripts\\python.exe -m alembic upgrade head
.venv\\Scripts\\python.exe -m app.seed
.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload
```

Buka dokumentasi interaktif di `http://localhost:8000/docs`.

Tiga berkas requirements refurbished:

| Berkas | Isi | Dipakai di |
|---|---|---|
| `requirements.txt` | runtime ringan (tanpa torch) | produksi: Vercel, Render, Docker |
| `requirements-ml.txt` | + torch + transformers | environment yang menjalankan NER asli |
| `requirements-dev.txt` | + pytest | development & test |

Akun demo (semua password: `ubah-password-ini`):

| Role | Email |
|---|---|
| Admin | `admin@sigap.id` |
| Pimpinan | `pimpinan@sigap.id` |
| BPBD Surabaya | `bpbd.surabaya@sigap.id` |
| BPBD Malang | `bpbd.malang@sigap.id` |

Ganti password akun demo sebelum digunakan di deployment publik.

## Konfigurasi backend ML

Default `.env.example` memakai fake backend supaya development tidak perlu GPU/model besar:

```env
ASR_BACKEND=fake
NER_BACKEND=fake
GEOCODER_BACKEND=fake
WHATSAPP_PROVIDER=log
STORAGE_BACKEND=local
```

Untuk integrasi produksi:

```env
ASR_BACKEND=whisper
NER_BACKEND=transformers
NER_MODEL_PATH=models/ner-indo-finetuned
GEOCODER_BACKEND=google
GOOGLE_MAPS_API_KEY=<server-side-key>
WHATSAPP_PROVIDER=fonnte
WHATSAPP_API_KEY=<provider-key>
STORAGE_BACKEND=supabase
```

Model ASR/NER dan kredensial **tidak** ditulis ke source code. Google Maps key hanya dipakai backend dan tidak pernah dikirim ke frontend.

## Endpoint utama

Semua endpoint selain health check memakai prefix `/api/v1`.

### Publik (tanpa login)

- `POST /api/v1/public/reports` — multipart teks atau audio, balas `202` + ID laporan
- `GET /api/v1/public/reports/{id}/status` — cek status laporan
- `GET /api/v1/public/reports/{id}` — detail transkripsi dan entitas
- `GET /api/v1/public/map/incidents` — titik lokasi laporan terverifikasi

### Auth

- `POST /api/v1/auth/login` — JWT untuk Admin/Pimpinan/BPBD

### Admin

- `GET /api/v1/admin/reports` — antrian laporan
- `PATCH /api/v1/admin/reports/{id}` — edit teks/entitas Date, Location, Disaster
- `POST /api/v1/admin/reports/{id}/verify` — `verified` atau `rejected`
- `POST /api/v1/admin/cases` — eskalasi laporan terverifikasi
- `GET /api/v1/admin/tasks` — tugas untuk dipantau
- `POST /api/v1/admin/tasks/{id}/verify-closure` — setujui/tolak bukti penutupan

### Pimpinan

- `GET /api/v1/pimpinan/dashboard` — statistik kejadian dan penanganan
- `POST /api/v1/pimpinan/penugasan` — tugaskan kasus ke satu/lebih BPBD
- `GET /api/v1/pimpinan/tasks/progress` — pantau status + riwayat laporan lapangan

### BPBD

- `GET /api/v1/bpbd/tasks` — tugas unit sendiri
- `PATCH /api/v1/bpbd/tasks/{id}/status` — `on_progress` atau `completed`
- `POST /api/v1/bpbd/tasks/{id}/field-reports` — deskripsi + foto bukti

- `GET /healthz` — health check deployment

## Testing

```bash
.venv\\Scripts\\python.exe -m pytest -q
```

Test memakai SQLite in-memory dan fake ASR/NER/geocoder/notifier, sehingga tidak membutuhkan API key, GPU, atau layanan eksternal. State machine diuji untuk mencegah eskalasi ganda, akses lintas-unit, transisi status ilegal, dan penutupan tanpa bukti.

## Deploy (Neon + Cloudflare R2 + Vercel/Render + Cloudflare Pages)

### Opsi A — Vercel (demo cepat, backend fake)

1. Database Neon sudah ada. Pakai **pooled connection string** dengan
   `postgresql+psycopg://` (driver psycopg3) dan `sslmode=require`.
2. Repo ini sudah siap Vercel: entrypoint di `api/index.py`, config di
   `vercel.json`, dan `.vercelignore` mengecualikan checkpoint NER 506 MB.
3. Di dashboard Vercel: **Add New → Project → import repo**, preset
   **FastAPI**, biarkan Root Directory `.` dan build command default.
4. Isi environment variables ( Production + Preview ):

   | Key | Value |
   |---|---|
   | `DATABASE_URL` | Neon pooled, `postgresql+psycopg://...?sslmode=require` |
   | `SECRET_KEY` | string acak minimal 32 karakter |
   | `APP_ENV` | `production` |
   | `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` |
   | `ASR_BACKEND` / `NER_BACKEND` / `GEOCODER_BACKEND` | `fake` |
   | `WHATSAPP_PROVIDER` | `log` |
   | `STORAGE_BACKEND` | `local` (demo) atau `r2` |
   | `MEDIA_ROOT` | `/tmp/sigap-media` |
   | `ALLOWED_ORIGINS` | URL frontend, tanpa slash di akhir |

5. Klik **Deploy**. Vercel memasang `requirements.txt` (ringan, tanpa torch).
6. Migrasi **tidak** dijalankan Vercel (serverless, banyak instance). Jalankan
   manual dari lokal:
   `.venv\\Scripts\\python.exe -m alembic upgrade head`
7. Set `VITE_API_URL=https://<backend-url>` di project frontend (tanpa
   `/api/v1`), lalu masukkan URL frontend ke `ALLOWED_ORIGINS`.

### Opsi B — Render (Docker, untuk NER asli)

1. Buat bucket Cloudflare R2 `sigap-media` + API token Object Read & Write.
   R2 free tier menyediakan 10 GB-bulan; tidak perlu langganan berbayar.
2. Hubungkan repo ini ke Render sebagai Docker Web Service. Render membaca
   `render.yaml`; health check di `/healthz`.
3. Isi `DATABASE_URL`, `ALLOWED_ORIGINS`, dan kredensial R2 sebagai
   environment variables di Render. Jangan pernah commit nilai rahasia.
4. `alembic upgrade head` dijalankan otomatis saat container start.
5. Deploy frontend ke Cloudflare Pages dan set `VITE_API_URL` ke URL Render.
   Masukkan URL Pages ke `ALLOWED_ORIGINS`.

### Batasan deployment

- **Vercel Hobby tidak bisa menjalankan NER asli.** Checkpoint 506 MB +
  torch melampaui batas bundle 500 MB. Pakai `NER_BACKEND=fake` di Vercel,
  atau hosting lain (Render/VPS) untuk model sungguhan.
- Vercel Functions berjalan serverless: cold start boleh beberapa detik.
- Render Free tidur setelah idle; request pertama bisa lambat.
- NER BERT-CRF memakai sekitar 282 MiB setelah model dimuat secara lokal.
  Puncak saat loading belum terukur; jika Render Free OOM, set
  `NER_BACKEND=fake` atau pilih hosting ber-RAM lebih besar.
- Untuk fase awal `STORAGE_BACKEND=local` agar API bisa diverifikasi tanpa
  menunggu R2. Setelah R2 siap, ganti ke `r2`. File dari local hilang bila
  container di-restart.
- Password default seed adalah demo; ganti sebelum production. Jangan ubah
  tanpa persetujuan pemilik akun.

## Struktur kode

- `app/api/` — validasi HTTP dan routing per aktor
- `app/services/` — logika pipeline dan adapter layanan luar
- `app/models/` — mapping ERD SQLAlchemy
- `app/schemas/` — kontrak request/response Pydantic
- `app/core/` — config, database, JWT, dependency role
- `tests/` — unit dan integration tests
- `docs/superpowers/specs/` — spesifikasi desain dari proposal
- `docs/superpowers/plans/` — urutan implementasi
