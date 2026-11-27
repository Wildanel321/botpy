# Koleksi Telegram Bot Independen (Python & Next.js)

Repository ini berisi koleksi aplikasi Telegram Bot independen: 5 bot khusus Python (`Long Polling`) serta **6 tema sistem yang masing-masing tersedia dalam 2 model**:
1. **Model Python (`python-telegram-bot` Long Polling)** di folder `bot_*`.
2. **Model Next.js (`App Router` + `grammy` Webhook API Route + `node:sqlite`)** di folder `nextjs_*`.

```text
botpy/
├── README.md                  (Ringkasan proyek, fitur, dan tech stack)
├── bot_beginner/              (Level 1: Bot stateless dasar - Python)
├── bot_intermediate/          (Level 2: SQLite, validasi admin, log, broadcast - Python)
├── bot_advanced/              (Level 3: Modular, RBAC, queue, scheduler, backup - Python)
├── bot_agri_inventory/        (Auto-reply Q&A inventaris pertanian & local KB - Python)
├── bot_laundry/               (Order laundry, QRIS static, teruskan WA Admin - Python)
│
├── bot_laundry_schedule/      (Tema 1: Penjadwalan Laundry Kiloan - Model Python)
├── nextjs_laundry_schedule/   (Tema 1: Penjadwalan Laundry Kiloan - Model Next.js)
├── bot_harvest_mgmt/          (Tema 2: Manajemen Hasil Panen - Model Python)
├── nextjs_harvest_mgmt/       (Tema 2: Manajemen Hasil Panen - Model Next.js)
├── bot_lost_found/            (Tema 3: Pelaporan Barang Hilang - Model Python)
├── nextjs_lost_found/         (Tema 3: Pelaporan Barang Hilang - Model Next.js)
├── bot_umkm_sales/            (Tema 4: Rekap Penjualan UMKM - Model Python)
├── nextjs_umkm_sales/         (Tema 4: Rekap Penjualan UMKM - Model Next.js)
├── bot_elec_inventory/        (Tema 5: Inventory Elektronik - Model Python)
├── nextjs_elec_inventory/     (Tema 5: Inventory Elektronik - Model Next.js)
├── bot_waste_mgmt/            (Tema 6: Pengelolaan Sampah - Model Python)
└── nextjs_waste_mgmt/         (Tema 6: Pengelolaan Sampah - Model Next.js)
```

---

## Ringkasan Fitur per Level

| Aspek | Bot 1: Beginner (`bot_beginner/`) | Bot 2: Intermediate (`bot_intermediate/`) | Bot 3: Advanced (`bot_advanced/`) |
| :--- | :--- | :--- | :--- |
| **Tujuan Utama** | Belajar dasar Telegram Bot API | Interaksi pengguna & simpan data | Operasional produksi & manajemen staf |
| **Perintah Utama** | `/start`, `/help`, `/info`, `/echo` + echo teks | `/start`, `/profile`, `/help`, `/stats`, `/broadcast` | `/start`, `/menu`, `/profile`, `/help`, `/dashboard`, `/bstats`, `/broadcast`, `/jobs`, `/backup`, `/admins`, `/setrole` |
| **Database** | Tidak ada (stateless) | SQLite (WAL mode) | SQLite (WAL mode) atau PostgreSQL via `DATABASE_URL` |
| **Hak Akses** | Publik (semua pengguna) | User & Admin (`ADMIN_IDS` + role DB) | Multi-admin RBAC 5 role (`superadmin`, `admin`, `operator`, `moderator`, `user`) |
| **Broadcast** | Tidak ada | Broadcast teks khusus admin | Wizard broadcast teks, foto, video, dan dokumen dengan target audiens |
| **Penjadwalan** | Tidak ada | Tidak ada | Penjadwalan persisten di database (tahan restart) + `/jobs` untuk pembatalan |
| **UI Interaktif** | Teks perintah standar | Teks perintah standar | `InlineKeyboardMarkup`, `CallbackQueryHandler`, dan `ConversationHandler` |
| **Rate Limit & Retry** | Penanganan dasar | Jeda `0.05s` + tangkap `RetryAfter` & `Forbidden` | `asyncio.Queue` + `RateLimiter` + backoff eksponensial (`TimedOut`/`NetworkError`) |
| **Logging** | Console logging standar | Console + `RotatingFileHandler` + tabel `activity_logs` | Logging JSON terstruktur (`.jsonl`) + `TokenRedactionFilter` + `audit_logs` |
| **Monitoring & Backup** | Tidak ada | Statistik ringkas `/stats` | `/dashboard` interaktif, `/bstats`, `/backup` terkompresi `.gz` + SHA-256 + retensi otomatis |

---

## Tech Stack & Arsitektur

### 1. Bahasa & Library Inti
- **Python 3.10+** (diuji pada Python 3.13.3): Mendukung sintaks modern `asyncio`, `dataclass`, `zoneinfo`, dan type hints.
- **`python-telegram-bot` (>= 22.0, < 23.0)**: Framework asynchronous berbasis `Application.builder()` dan `run_polling()` untuk komunikasi Long Polling ke Telegram Bot API.
- **`python-dotenv`**: Memuat konfigurasi sensitif (`BOT_TOKEN`, kredensial database, daftar ID admin) dari `.env` agar tidak tertulis langsung di kode sumber.

### 2. Penyimpanan Data & Backup
- **`sqlite3` (Built-in Python)**: Digunakan pada `bot_intermediate` dan sebagai default pada `bot_advanced` dengan `PRAGMA journal_mode=WAL;` untuk mencegah lock contention saat membaca dan menulis bersamaan.
- **`psycopg[binary]` (>= 3.2.0)**: Driver PostgreSQL pada `bot_advanced` untuk lingkungan produksi berskala lebih besar melalui abstraksi `DatabaseRepository`.
- **Backup Terkompresi (`app/backup.py`)**: Memakai SQLite Online Backup API atau `pg_dump`, dikompresi dengan `gzip`, diverifikasi menggunakan hash `SHA-256`, dan dipangkas otomatis sesuai `BACKUP_RETENTION`.

### 3. Keamanan, Antrean, & Observabilitas
- **RBAC (`app/security.py`)**: Pemisahan izin granular (`admin.manage`, `broadcast.send`, `broadcast.schedule`, `dashboard.view`, `backup.create`, `users.view`) dengan decorator `@require_permission`.
- **Token Protection (`app/logging_setup.py`)**: `TokenRedactionFilter` menyensor token Telegram sebelum log ditulis ke disk atau konsol.
- **Rate Limiter & Queue (`app/queue_worker.py`)**: Antrean `asyncio.Queue` menjaga kecepatan kirim di bawah batas global API Telegram dan menonaktifkan user secara otomatis saat menerima error `Forbidden`.

### 4. Pengembangan & Pengujian
- **Pengujian Otomatis (`pytest` + `pytest-asyncio`)**: Setiap bot memiliki suite pengujian sendiri dengan mock `AsyncMock` untuk memvalidasi handler, RBAC, antrean, scheduler, backup, dan redaksi token tanpa memerlukan koneksi ke server Telegram.
- **Target Lingkungan**:
  - **Development**: Windows 11 (PowerShell + virtual environment `.venv` per folder).
  - **Production**: Ubuntu VPS dengan unit `systemd` terpisah per bot dan file `.env` berizin `chmod 600`.

---

## Summary & Panduan Cepat

### Kapan Memilih Masing-Masing Bot?
1. **Gunakan `bot_beginner`** jika Anda ingin mempelajari struktur dasar handler `CommandHandler`, `MessageHandler`, pengambilan input argumen `context.args`, dan alur Long Polling tanpa kerumitan database.
2. **Gunakan `bot_intermediate`** jika Anda membutuhkan bot komunitas atau pengumuman sederhana dengan registrasi user di SQLite, pemeriksaan profil, pembatasan perintah admin, serta pencatatan aktivitas.
3. **Gunakan `bot_advanced`** jika Anda membangun bot operasional serius yang dikelola banyak staf dengan role berbeda, membutuhkan pengiriman media terjadwal, antrean anti-rate-limit, dashboard monitoring di Telegram, dan backup berkala.

### Cara Menjalankan Salah Satu Bot (Contoh)
Masuk ke folder bot yang dipilih (masing-masing mandiri):

```powershell
cd bot_beginner   # atau bot_intermediate / bot_advanced / bot_agri_inventory / bot_laundry
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env dan isi BOT_TOKEN unik dari @BotFather
python bot.py
```

### Tautan Dokumentasi, Model Next.js, & PDF per Bot

| Tema / Bot | Model Python (Long Polling) | Model Next.js (Webhook) | PDF / Catatan |
| :--- | :--- | :--- | :--- |
| **Bot 1 (Beginner)** | [bot_beginner/README.md](bot_beginner/README.md) | - | [panduan-bot-beginner.pdf](bot_beginner/docs/panduan-bot-beginner.pdf) |
| **Bot 2 (Intermediate)** | [bot_intermediate/README.md](bot_intermediate/README.md) | - | [panduan-bot-intermediate.pdf](bot_intermediate/docs/panduan-bot-intermediate.pdf) |
| **Bot 3 (Advanced)** | [bot_advanced/README.md](bot_advanced/README.md) | - | [panduan-bot-advanced.pdf](bot_advanced/docs/panduan-bot-advanced.pdf) |
| **Bot 4 (Agri Inventory Q&A)** | [bot_agri_inventory/README.md](bot_agri_inventory/README.md) | - | Local KB TF-IDF |
| **Bot 5 (Laundry QRIS + WA)** | [bot_laundry/README.md](bot_laundry/README.md) | - | QRIS Static + `wa.me` |
| **Tema 1 (Penjadwalan Laundry Kiloan)** | [bot_laundry_schedule/README.md](bot_laundry_schedule/README.md) | [nextjs_laundry_schedule/README.md](nextjs_laundry_schedule/README.md) | Slot kapasitas kg |
| **Tema 2 (Manajemen Hasil Panen)** | [bot_harvest_mgmt/README.md](bot_harvest_mgmt/README.md) | [nextjs_harvest_mgmt/README.md](nextjs_harvest_mgmt/README.md) | Grade & distribusi |
| **Tema 3 (Pelaporan Barang Hilang)** | [bot_lost_found/README.md](bot_lost_found/README.md) | [nextjs_lost_found/README.md](nextjs_lost_found/README.md) | Auto-matching + foto |
| **Tema 4 (Rekap Penjualan UMKM)** | [bot_umkm_sales/README.md](bot_umkm_sales/README.md) | [nextjs_umkm_sales/README.md](nextjs_umkm_sales/README.md) | Omzet, laba, void |
| **Tema 5 (Inventory Elektronik)** | [bot_elec_inventory/README.md](bot_elec_inventory/README.md) | [nextjs_elec_inventory/README.md](nextjs_elec_inventory/README.md) | Serial & garansi |
| **Tema 6 (Pengelolaan Sampah)** | [bot_waste_mgmt/README.md](bot_waste_mgmt/README.md) | [nextjs_waste_mgmt/README.md](nextjs_waste_mgmt/README.md) | Saldo & poin warga |
