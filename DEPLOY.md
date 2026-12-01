# Rencana Deployment SIGAP — Jalur B3 (Hybrid)

## Jalur produksi aktif — Des 2026 (HF Static + Railway + Neon)

| Komponen | Layanan |
|---|---|
| Frontend | [HF Static Space](https://huggingface.co/docs/hub/spaces-sdks-static) (gratis) |
| Backend API | [Railway](https://railway.com) Trial — Docker, 1 GB RAM |
| Database | Neon PostgreSQL (pooled, `postgresql+psycopg://`) |
| NER | **ONNX int8** (`NER_BACKEND=onnx`) — tanpa torch di image |
| Model NER | Repo privat [`Kharas1130/sigap-ner-model`](https://huggingface.co/Kharas1130/sigap-ner-model) |
| File | `STORAGE_BACKEND=local` dulu (foto hilang saat redeploy) |

**Kenapa bukan HF Docker Space:** akun gratis tidak bisa menjalankan Docker/Gradio
Space (butuh PRO). Backend FastAPI tetap di Railway; frontend hanya file
statis di HF.

### Model NER (sudah diunggah ke HF)

1. Lokal: `scripts/export_ner_onnx.py` → folder `onnx/` (int8 ~119 MB).
2. Unggah: `sh scripts/upload_ner_onnx_hf.sh` (atau `hf upload` per berkas).
3. Railway build: set **build secret** `HF_MODEL_TOKEN` (token HF dengan akses
   baca repo privat) dan opsional `HF_MODEL_REPO=Kharas1130/sigap-ner-model`.
   Jika `onnx/ner_bert_crf_int8.onnx` ada di konteks build, unduhan HF dilewati.

### Railway (backend)

1. Hubungkan repo `Capstone-BackEnd`, builder **Dockerfile** (`railway.json`).
2. Variabel runtime:

| Key | Nilai |
|---|---|
| `DATABASE_URL` | Neon pooled + `+psycopg` + `?sslmode=require` |
| `SECRET_KEY` | acak ≥32 karakter |
| `APP_ENV` | `production` |
| `NER_BACKEND` | `onnx` |
| `NER_MODEL_PATH` | `/srv/app/onnx` |
| `ASR_BACKEND` / `GEOCODER_BACKEND` | `fake` |
| `STORAGE_BACKEND` / `MEDIA_ROOT` | `local` / `/srv/app/media` |
| `ALLOWED_ORIGINS` | URL HF Space frontend, tanpa slash akhir |

3. Build secret: `HF_MODEL_TOKEN` (wajib bila model tidak disalin lewat git).
4. Setelah deploy: `GET /healthz` → `{"status":"ok"}`; migrasi jalan otomatis
   di `CMD` container.

**RAM terukur lokal (Docker):** ~312 MiB setelah model NER ONNX termuat — muat
Trial 1 GB.

### HF Static (frontend)

Repo frontend: `SIGAP WEB/SIGAP WEB`.

```bash
export VITE_API_URL=https://<nama-service>.up.railway.app
sh scripts/build-prod.sh
```

Buat Space `Kharas1130/sigap-web`, SDK **static**, unggah isi `dist/` + lihat
`hf-space/README.md` untuk header YAML. Set `ALLOWED_ORIGINS` di Railway ke
`https://kharas1130-sigap-web.hf.space` (sesuaikan slug Space).

### Verifikasi singkat

- Lapor teks publik → `status_proses: selesai`, entitas `sumber: ner`.
- Login admin → ekspor Excel 200.

---

Tanggal dokumen asli: 2026-10-19. Bagian di bawah ini menyimpan catatan jalur
Cloudflare Pages + Render (arsitektur lama); angka NER/transformers di sana
**sudah diganti** oleh ONNX di jalur HF+Railway di atas.

Tanggal pembaruan jalur HF+Railway: 2026-12-01

## Keputusan yang sudah disepakati

| Komponen | Layanan | Alasan |
|---|---|---|
| Frontend | **Cloudflare Pages** | Static build Vite, gratis, preview per branch |
| Backend API + NER | **Render (Docker)** | Free tier 512 MB RAM; NER BERT-CRF terukur ~282 MiB saat model termuat, jadi masih muat |
| Database | **Neon PostgreSQL** | Gratis, autoscaling, branching per preview |
| File (audio/foto) | **Cloudflare R2** | Free tier 10 GB/bulan tanpa kartu kredit; kompatibel S3 |
| NER / ASR | **NER: `transformers` (model tim)** · **ASR: `fake`** | Model NER sudah dilatih dan dipakai; Whisper masih `fake` karena model ASR belum siap |

Kenapa bukan Cloudflare penuh: Workers RAM 128 MB dan CPU 10 ms (free) /
1 GB dan 5 mnt (berbayar). NER Indonesia fine-tuned butuh ratusan MB RAM.
SQLAlchemy + psycopg native juga tidak jalan di Workers. Karena itu backend
tetap Python di Docker.

Kenapa bukan Hugging Face Spaces: Spaces dengan **Docker SDK menolak
pembuatan repo di akun free** — server HF membalas `402 Payment Required`
("hosting Gradio and Docker Spaces on free cpu-basic requires a PRO
subscription"). Render Free menyediakan Docker runtime tanpa langganan.

## Prasyarat sebelum mulai

- Akun Cloudflare (Pages + R2)
- Akun Render
- Akun Neon
- Kode terpush ke GitHub (`Ruler02/Capstone-BackEnd` + repo frontend)

---

## Tahap 1 — Neon PostgreSQL

1. Buat project → pilih region `ap-southeast-1` (dekat pengguna Indonesia).
2. Salin connection string (mode **Pooled** / endpoint pooler, bukan direct).
3. **Tambahkan prefiks driver `+psycopg`.** Neon memberi string
   `postgresql://...`, tetapi aplikasi hanya memasang driver **psycopg3**
   (bukan psycopg2), jadi SQLAlchemy tidak akan menemukan driver dan startup
   gagal. Format yang benar:

   `postgresql+psycopg://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`

4. Simpan `?sslmode=require` — Neon menolak koneksi tanpa TLS.
5. Catat `neon.tech` ini *bukan* hostname lama `supabase.co` yang ternyata
   sudah tidak ada.
6. **Rotasi password Neon sebelum dipakai produksi.** Kalau connection string
   pernah dibagikan lewat chat, email, atau commit, anggap password itu
   bocor: Dashboard → project → **Reset password** → pakai string baru
   hanya di Space Secret dan file lokal yang gitignored (`.neon_url`).
   Jangan pernah menulis password baru ke repo atau chat.

### Menjalankan migrasi

Alembic butuh akses langsung ke Postgres. Jalankan dari mesin lokal:

```bash
DATABASE_URL="<neon-uri>" alembic upgrade head
```

Jika tabel sudah ada dari pengerjaan sebelumnya, jangan pakai `upgrade`
(lima `DuplicateTable`). Cukup tandai revisi:

```bash
DATABASE_URL="<neon-uri>" alembic stamp head
```

Lalu isi akun demo:

```bash
DATABASE_URL="<neon-uri>" python -m app.seed
DATABASE_URL="<neon-uri>" python -m app.seed_demo
```

### Branching

Neon membuat branch lewat Dashboard → Branches. Branchnya adalah salinan
snapshot database. Kegunaan utamanya: satu branch per preview deployment
atau per developer, supaya schema experiment tidak mengganggu `main`.

Ini membutuhkan migrasi yang bisa dijalankan ulang dengan aman (idempoten),
yang sudah kita punya lewat guard `if db.get(...) is None` di `seed_demo`.

---

## Tahap 2 — Cloudflare R2

1. Dashboard → R2 → Create bucket, nama: `sigap-media`.
2. Buat API token (My Profile → API Tokens → Create Token) dengan izin
   **Object Read & Write** untuk bucket itu saja.
3. Catat tiga nilai:
   - `R2_ACCOUNT_ID` — di dashboard R2 (halaman overview bucket)
   - `R2_ACCESS_KEY_ID`
   - `R2_SECRET_ACCESS_KEY`
4. `STORAGE_BACKEND=r2`.

Catatan: R2 memberi `subdomain` publik gratis, tapi file kita sengaja
**private** (bukti laporan berisi nomor telepon pelapor). Akses dibuka
lewat presigned URL hanya bila frontend perlu menampilkan foto — endpoint
presigned belum ada di kode.

---

## Tahap 3 — Render (backend)

1. New → Web Service → connect repo GitHub `Ruler02/Capstone-BackEnd`.
2. Render membaca `render.yaml` di root. Runtime Docker, health `/healthz`.
3. Environment variable: **Sync: false** (isi manual) vs nilai tetap.

| Key | Nilai |
|---|---|
| `DATABASE_URL` | dari Neon, pooled, format `postgresql+psycopg://...?sslmode=require` |
| `SECRET_KEY` | biarkan Render `generateValue` |
| `ALLOWED_ORIGINS` | URL Pages + URL Render, dipisah koma |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | dari tahap 2 |
- `STORAGE_BACKEND=local` untuk fase 1; ganti menjadi `r2` setelah bucket dan token sudah diisi.
| `GOOGLE_MAPS_API_KEY` | boleh kosong (geocoder `fake`) |

Nilai tetap di `render.yaml`: `NER_BACKEND=transformers`,
`NER_MODEL_PATH=/srv/app/Model-20261025T155233Z-1-001/Model`,
`STORAGE_BACKEND=local`, `R2_BUCKET=sigap-media`, `ASR_BACKEND=fake`,
`GEOCODER_BACKEND=fake`, `WHATSAPP_PROVIDER=log`, `APP_ENV=production`.

4. Build memakai `Dockerfile`; start command:
   `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

### Batasan free tier yang harus diketahui

- **Render free tidur setelah idle.** Request pertama setelah tidur bisa
  20–30 detik.
- **RAM 512 MB.** NER BERT-CRF terukur ~282 MiB setelah model termuat
  (Docker stats lokal). Puncak saat model di-load perlu diuji lagi di Render;
  jika service OOM, ubah `NER_BACKEND=fake`.
- **Checkpoint model ikut di repo** (±484 MB) lewat **Git LFS**. Render
  menjalankan `git lfs pull` saat build; jika tidak ada, `COPY Model-.../Model`
  gagal.
- **ASR tetap `fake`.** Whisper belum diintegrasikan.

### Tahap storage: local dulu, R2 menyusul

`build_storage()` dipanggil di setiap POST laporan, termasuk laporan teks.
Jadi deploy fase pertama memakai `STORAGE_BACKEND=local`. Setelah R2 siap,
isi ketiga kredensial bucket dan ubah `STORAGE_BACKEND=r2`. Risiko fase local:
file akan hilang saat container restart.
- **CORS.** Frontend Pages memanggil API Render lintas domain, jadi
  `ALLOWED_ORIGINS` harus memuat URL Pages produksi **dan** URL Render.
- **Migrasi jalan otomatis saat start** (`alembic upgrade head` sebelum
  uvicorn). Neon sudah di head `925b4dc5ea17` dan migrasi di dalam container
  terverifikasi aman (tidak membuat tabel duplikat).
- **RAM.** Container lokal terukur 282 MiB setelah model termuat; peak
  pemuatan model belum terukur di Render. Catat angkanya dari dashboard
  Render setelah deploy.

---

## Tahap 4 — Cloudflare Pages (frontend)

Repo frontend: `SIGAP WEB/SIGAP WEB`.

1. Pages → Create → connect repo frontend.
2. Build settings:

| Field | Nilai |
|---|---|
| Build command | `npm ci && npm run build` |
| Build output dir | `dist` |
| Node | 20+ (Vite 8 butuh ≥20; di mesin lokal Node 18 gagal) |

3. Environment variables:

```
VITE_API_URL=https://<backend-render-url>
```

4. Deploy. URL produksi: `https://<project>.pages.dev`.

Dua catatan konfigurasi yang sudah dikerjakan di kode:

- `src/api/client.js` memakai `BASE_URL` dari `VITE_API_URL`. Nilai kosong
  di development sehingga Vite proxy tetap bekerja — tidak ada perubahan
  perilaku lokal.
- CORS backend harus menyertakan domain Pages itu.

---

## Tahap 5 — Verifikasi end-to-end

Urutan pemeriksaan setelah semua tahap selesai:

1. `GET https://<backend>/healthz` → `{"status":"ok"}`
2. Buka `https://<pages>.pages.dev` → cek CORS (Network tab, tidak boleh
   ada error `Access-Control-Allow-Origin`)
3. Login `admin@sigap.id` → dashboard termuat dari Neon
4. Kirim laporan teks dari halaman pelapor → status `selesai`
5. Verifikasi laporan di admin → eskalasi kasus
6. Pimpinan buat penugasan → tim daerah muncul di daftar tugas
7. Tim daerah memperbarui status + upload foto → file masuk ke R2 bucket
8. Cek `GET /api/v1/public/map/incidents` → titik peta muncul

Untuk peta Leaflet, tile OpenStreetMap butuh internet — bukan bagian
dari deployment ini.

---

## Yang belum dikerjakan di tahap ini (perlu putusan terpisah)

- **NER BERT-CRF** sudah diintegrasikan dan lulus uji lokal; checkpoint ±484 MB dikirim lewat Git LFS agar ikut ada di image Docker. Kalau Render Free ternyata OOM saat model dimuat, alternatifnya: turunkan `NER_BACKEND=fake` (alur tetap jalan, ekstraksi entitas dimock), atau pindah ke layanan ber-RAM lebih besar — pilihan yang mengubah stack butuh persetujuan.
- **ASR asli** belum diimplementasikan; saat ini tetap `fake`.
- **Presigned URL foto.** Frontend belum pernah menampilkan isi foto dari
  bucket; hanya menyimpan path. Perlu endpoint baru bila foto harus tampil.
- **Supabase diganti Neon.** Seluruh `SupabaseStorage` masih ada di kode
  (`STORAGE_BACKEND=supabase`) dan dipertahankan sebagai opsi. `DATABASE_URL`
  yang sekarang menunjuk SQLite lokal, bukan Supabase.
- **Repo frontend di GitHub.** Belum dicek apakah sudah terpush — Pages
  butuh repo terpusat.

---

## Urutan kerja yang disarankan

```
Neon (migrasi + seed)  ─┐
R2 (token)             ─┼→ Render (backend live) ─→ Pages (frontend) ─→ E2E check
GitHub repo frontend    ─┘
```

Backend harus hidup dulu sebelum Pages, karena halaman manapun akan
gagal fetch kalau API tidak tersedia.
