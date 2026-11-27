# Bot 3: Bot Profesional (Advanced)

Telegram Bot berarsitektur modular dengan multi-admin RBAC, wizard broadcast multimedia (teks, foto, video, dokumen), penjadwalan persisten, antrean pengiriman dengan rate limiting dan retry eksponensial, dashboard monitoring berbasis Telegram, dukungan SQLite atau PostgreSQL, logging terstruktur JSON dengan token redaction, serta backup database terkompresi.

## 1. Struktur Direktori

```text
bot_advanced/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py
├── app/
│   ├── __init__.py
│   ├── backup.py
│   ├── config.py
│   ├── keyboards.py
│   ├── logging_setup.py
│   ├── main.py
│   ├── queue_worker.py
│   ├── scheduler.py
│   ├── security.py
│   ├── db/
│   │   ├── __init__.py
│   │   └── repository.py
│   └── handlers/
│       ├── __init__.py
│       ├── admin.py
│       ├── broadcast.py
│       ├── callbacks.py
│       ├── dashboard.py
│       ├── errors.py
│       └── user.py
├── docs/
│   └── panduan-bot-advanced.pdf
├── backups/             (dibuat otomatis)
├── data/                (dibuat otomatis jika memakai SQLite)
├── logs/                (dibuat otomatis)
└── tests/
    └── test_bot.py
```

## 2. Penjelasan Arsitektur & Modul

- `app/config.py`: Memuat environment variables, validasi `TIMEZONE`, `RATE_LIMIT_PER_SEC`, `DATABASE_URL`, dan menyamarkan token saat object dicetak (`masked_token`).
- `app/logging_setup.py`: Logging JSON terstruktur ke `logs/bot_advanced.jsonl` dengan `TokenRedactionFilter` agar `BOT_TOKEN` tidak pernah muncul di file log.
- `app/security.py`: Matriks RBAC dengan 5 role (`superadmin`, `admin`, `operator`, `moderator`, `user`) dan decorator `@require_permission(...)`.
- `app/db/repository.py`: Abstraksi database yang mendukung SQLite (`sqlite:///...`) maupun PostgreSQL (`postgresql://...`) dalam satu antarmuka konsisten.
- `app/queue_worker.py`: Antrean `asyncio.Queue` dengan `RateLimiter` dan retry otomatis (menghormati `RetryAfter` serta backoff eksponensial untuk `TimedOut` dan `NetworkError`).
- `app/scheduler.py`: Memeriksa database secara berkala untuk memicu job terjadwal (tahan restart) dan menjalankan auto-backup periodik.
- `app/backup.py`: Membuat arsip `.gz` (memakai SQLite Online Backup API atau `pg_dump`), menghitung SHA-256, dan membersihkan backup lama sesuai `BACKUP_RETENTION`.
- `app/handlers/*` & `app/keyboards.py`: Menangani menu inline, wizard broadcast multi-tahap, dashboard monitoring, manajemen role, dan error global.

## 3. Panduan Instalasi (Windows 11)

1. Masuk ke folder `bot_advanced`:
   ```powershell
   cd c:\Users\Wildan\Documents\coderr\botpy\bot_advanced
   ```
2. Buat dan aktifkan virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Pasang dependensi:
   ```powershell
   pip install -r requirements.txt
   ```
4. Salin `.env.example` menjadi `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
5. Isi `BOT_TOKEN` unik untuk Bot Profesional dan `SUPERADMIN_IDS` (User ID Anda). Secara default `DATABASE_URL=sqlite:///data/bot_advanced.db` langsung siap pakai. Jika ingin memakai PostgreSQL, ubah `DATABASE_URL=postgresql://user:password@localhost:5432/bot_advanced`.

## 4. Panduan Konfigurasi BotFather

1. Buat bot ketiga yang terpisah melalui `@BotFather` dengan `/newbot`.
2. Masukkan token ke `bot_advanced/.env`.
3. Kirim `/setcommands` ke `@BotFather`:
   ```text
   start - Registrasi akun dan tampilkan menu interaktif
   menu - Buka menu tombol inline
   profile - Informasi profil dan role Anda
   help - Daftar perintah sesuai role
   dashboard - Dashboard monitoring sistem (staf)
   bstats - Statistik pengiriman broadcast (staf)
   broadcast - Wizard broadcast teks dan media (admin/operator)
   jobs - Daftar dan pembatalan job terjadwal
   backup - Backup database terkompresi (admin/superadmin)
   admins - Daftar admin dan staf
   setrole - Ubah role user (superadmin)
   ```

## 5. Cara Menjalankan Secara Lokal

```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_advanced
.\.venv\Scripts\Activate.ps1
python bot.py
```

## 6. Cara Testing Setiap Fitur

### A. Pengujian Otomatis (Unit & Integration Test)
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

### B. Pengujian Manual di Telegram
1. **Menu & Inline Keyboard (`/start` / `/menu`)**: Pastikan tombol menu tampil sesuai role Anda.
2. **Multi-Admin RBAC (`/admins` & `/setrole`)**:
   - Minta akun kedua menjalankan `/start`.
   - Dari akun superadmin, jalankan `/setrole <user_id_kedua> operator`.
   - Verifikasi user kedua bisa membuka `/dashboard` dan `/broadcast`, tetapi ditolak saat memanggil `/backup` atau `/setrole`.
3. **Broadcast Multimedia (`/broadcast`)**:
   - Kirim `/broadcast`, kirim teks, foto, video, atau dokumen dengan caption.
   - Pilih target (`Semua Pengguna Aktif` atau `Khusus Admin/Staf`), pilih `Kirim Sekarang`, lalu konfirmasi.
4. **Penjadwalan Broadcast**:
   - Ulangi `/broadcast`, pilih `Jadwalkan Pengiriman`, masukkan waktu 2 menit ke depan (`YYYY-MM-DD HH:MM`), konfirmasi.
   - Cek `/jobs` untuk melihat status `scheduled` atau menguji tombol `Batalkan Job`.
5. **Dashboard Monitoring (`/dashboard`)**:
   - Tekan tombol `Refresh`, `Antrean`, `Statistik Broadcast`, dan `Jalankan Backup Sekarang`.
6. **Backup & Keamanan Token**:
   - Cek folder `backups/` untuk file `.db.gz` baru.
   - Buka `logs/bot_advanced.jsonl` dan pastikan baris log berformat JSON valid serta tidak mengandung token bot.

## 7. Troubleshooting

- **`ZoneInfoNotFoundError` di Windows**: Pasang paket `tzdata` jika Windows tidak menyediakan basis data zona waktu IANA (`pip install tzdata`), atau pastikan Python 3.13 sudah menyertakannya.
- **`psycopg` gagal terhubung ke PostgreSQL**: Periksa service PostgreSQL aktif, kredensial `DATABASE_URL` benar, dan firewall/pg_hba.conf mengizinkan koneksi lokal.
- **`pg_dump gagal` saat `/backup` mode PostgreSQL**: Pastikan `postgresql-client` terpasang di PATH server (`sudo apt install postgresql-client` di Ubuntu).
- **Scheduled job terlambat beberapa detik**: Normal karena interval polling default `SCHEDULER_POLL_INTERVAL=5` detik; Anda bisa mengecilkan ke `2` jika perlu presisi lebih tinggi.

## 8. Panduan Deployment ke Ubuntu VPS

1. Siapkan direktori `/opt/telegram-bots/bot_advanced` di Ubuntu VPS.
2. Jika memakai PostgreSQL di VPS:
   ```bash
   sudo apt update && sudo apt install -y postgresql postgresql-client python3-venv
   sudo -u postgres psql -c "CREATE USER botuser WITH PASSWORD 'password_kuat';"
   sudo -u postgres psql -c "CREATE DATABASE bot_advanced OWNER botuser;"
   ```
3. Pasang environment & konfigurasi:
   ```bash
   cd /opt/telegram-bots/bot_advanced
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   nano .env
   chmod 600 .env
   ```
4. Buat service `/etc/systemd/system/bot-advanced.service`:
   ```ini
   [Unit]
   Description=Telegram Bot Profesional (Modular + Queue + Scheduler)
   After=network-online.target postgresql.service
   Wants=network-online.target

   [Service]
   Type=simple
   User=www-data
   WorkingDirectory=/opt/telegram-bots/bot_advanced
   ExecStart=/opt/telegram-bots/bot_advanced/.venv/bin/python /opt/telegram-bots/bot_advanced/bot.py
   Restart=always
   RestartSec=5
   StandardOutput=journal
   StandardError=journal

   [Install]
   WantedBy=multi-user.target
   ```
5. Jalankan service:
   ```bash
   sudo chown -R www-data:www-data /opt/telegram-bots/bot_advanced
   sudo systemctl daemon-reload
   sudo systemctl enable --now bot-advanced
   sudo journalctl -u bot-advanced -f
   ```
