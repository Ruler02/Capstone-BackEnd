# Deployment progress — SIGAP BNPB

**Status:** API Docker sudah diuji lokal dan terhubung ke Neon. Konfigurasi
deploy Vercel sudah disiapkan; **belum ada URL production yang diverifikasi**.

## Stack aktual
- Backend: **Vercel (Hobby)** untuk demo, Render Free (Docker) sebagai alternatif
- Frontend: Cloudflare Pages (atau Vercel) — belum ada repo GitHub
- Database: Neon PostgreSQL
- Media: Cloudflare R2 (opsional fase 1)
- ASR: fake

## Bukti verifikasi
- `pytest`: 69 passed
- Docker image `sigap-api:local`: build sukses (14/14; 512.5s)
- Migrasi dari container ke Neon: PostgreSQL/PostgresqlImpl; tanpa DuplicateTable
- `GET /healthz`: `{"status":"ok"}` di localhost:8000
- `GET /api/v1/public/map/incidents`: 13 insiden dari Neon
- `POST /api/v1/public/reports`: HTTP 202; ID `LPR-X98S3W2K`
- Docker stats: 282.1 MiB / 5.642 GiB setelah NER model termuat; peak startup belum dicatat
- GitHub `Ruler02/Capstone-BackEnd`: commit `17f85ff` sudah didorong; LFS 506 MB sukses

## Tahap 2 — sudah dikerjakan di repo

| Perubahan | Berkas | Alasan |
|---|---|---|
| Requirements dipisah: runtime ringan vs ML vs dev | `requirements.txt`, `requirements-ml.txt`, `requirements-dev.txt` | Torch + Transformers (±2 GB) membuat bundle Vercel melebihi batas 500 MB |
| Checkpoint NER keluar dari image Docker | `Dockerfile` (`ARG INCLUDE_NER_MODEL=0`) | Model 506 MB tidak lagi ter-*bundle* ke image produksi |
| `DATABASE_URL` dinormalkan otomatis | `app/core/config.py` | Menghilangkan bug prefix ganda `postgresql+psycopg://postgresql://...` dan konversi `postgresql://` → `postgresql+psycopg://` |
| Fail-fast konfigurasi produksi | `app/core/config.py` | `APP_ENV=production` menolak `SECRET_KEY` default/pendek dan `DATABASE_URL` sqlite |
| Entrypoint Vercel + config | `api/index.py`, `vercel.json`, `.vercelignore` | Vercel butuh instance FastAPI bernama `app` di `api/index.py` |
| `.env.docker` diabaikan Git | `.gitignore` | Berkas ini berisi password Neon; `git add .` bisa mem-commitnya |
| Guard `.env.*` | `.gitignore` | Mencegah semua berkas env masuk repo, kecuali `.env.example` |

Status test: **69 passed** (termasuk test baru `tests/test_config.py`).

## Tindakan manual berikutnya

### 1. Isi environment variable Vercel

| Key | Value |
|---|---|
| `DATABASE_URL` | Neon **pooled**, `postgresql+psycopg://...neon.tech/neondb?sslmode=require` |
| `SECRET_KEY` | string acak minimal 32 karakter (Vercel bisa generate) |
| `APP_ENV` | `production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` |
| `ASR_BACKEND` | `fake` |
| `NER_BACKEND` | `fake` |
| `GEOCODER_BACKEND` | `fake` |
| `WHATSAPP_PROVIDER` | `log` |
| `STORAGE_BACKEND` | `local` (untuk demo) atau `r2` (butuh 3 kredensial R2) |
| `MEDIA_ROOT` | `/tmp/sigap-media` |
| `ALLOWED_ORIGINS` | URL frontend, tanpa slash di akhir |

### 2. Deploy

Isi env di dashboard → **Deploy**. Vercel membaca `vercel.json` dan
mengpasang `requirements.txt` (ringan). Migrasi **tidak** dijalankan Vercel
(serverless, banyak instance) — jalankan manual dari lokal:

```bash
DATABASE_URL="<neon-uri>" .venv/Scripts/python.exe -m alembic upgrade head
```

### 3. Seed akun demo (opsional, sekali)

```bash
DATABASE_URL="<neon-uri>" .venv/Scripts/python.exe -m app.seed
```

### 4. Frontend

Buat repo GitHub untuk folder `C:\Users\Khai\Downloads\SIGAP WEB\SIGAP WEB`,
lalu Cloudflare Pages (build `npm ci && npm run build`, output `dist`,
Node 22) atau Vercel. Set `VITE_API_URL=https://<backend-url>` (tanpa
`/api/v1`), lalu masukkan URL frontend ke `ALLOWED_ORIGINS`.

### 5. Keamanan

- Password Neon pernah terpapar di chat. **Rotasi** dari Neon Dashboard →
  project → Reset password; string baru hanya di Vercel env + file lokal
  gitignored.
- Password demo `ubah-password-ini` belum diganti — perlu persetujuan eksplisit
  karena mengubah akun demo.
- `ALLOWED_ORIGINS` pada demo Vercel: backend dan frontend sama-sama di
  domain `vercel.app`. Origin `https://nama.vercel.app` berbeda untuk tiap
  project, jadi keduanya wajib didaftarkan.

## Belum terverifikasi

- Production URL/HTTP; jangan klaim sudah deployed sebelum endpoint merespons.
- Vercel build dan durasi cold start.
- Upload R2, Pages deployment, CORS production.
- NER asli di hosting (model 506 MB + torch tidak muat di Hobby).
