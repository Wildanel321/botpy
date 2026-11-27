# Bot 2: Bot Menengah (Intermediate)

Telegram Bot interaktif dengan penyimpanan SQLite, registrasi pengguna, profil, validasi admin, broadcast massal, logging aktivitas ke file serta database, dan penanganan error terpusat.

## 1. Struktur Direktori

```text
bot_intermediate/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py
├── config.py
├── database.py
├── handlers.py
├── validators.py
├── docs/
│   └── panduan-bot-intermediate.pdf
├── data/                (dibuat otomatis saat dijalankan)
├── logs/                (dibuat otomatis saat dijalankan)
└── tests/
    └── test_bot.py
```

## 2. Penjelasan File

- `config.py`: Memuat dan memvalidasi `BOT_TOKEN`, daftar `ADMIN_IDS`, path SQLite, dan path log dari `.env`.
- `database.py`: Layer SQLite dengan mode WAL (`PRAGMA journal_mode=WAL`) untuk tabel `users`, `activity_logs`, dan `broadcast_history`.
- `validators.py`: Fungsi validasi hak admin (`is_admin`), validasi registrasi pengguna, dan validasi panjang teks broadcast (maks 4096 karakter).
- `handlers.py`: Handler `/start`, `/help`, `/profile`, `/stats`, `/broadcast`, serta `error_handler` global.
- `bot.py`: Mengatur `RotatingFileHandler` + console logging, menginisialisasi skema SQLite, dan menjalankan Long Polling.

## 3. Panduan Instalasi (Windows 11)

1. Masuk ke folder `bot_intermediate`:
   ```powershell
   cd c:\Users\Wildan\Documents\coderr\botpy\bot_intermediate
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
5. Dapatkan User ID Telegram Anda dari `@userinfobot`, lalu isi `BOT_TOKEN` dan `ADMIN_IDS` di `.env`.

## 4. Panduan Konfigurasi BotFather

1. Buat bot baru yang terpisah dari Bot Pemula melalui `@BotFather` dengan perintah `/newbot`.
2. Simpan token unik tersebut di `bot_intermediate/.env`.
3. Kirim `/setcommands` ke `@BotFather` untuk bot ini:
   ```text
   start - Registrasi dan perbarui data pengguna
   profile - Lihat profil dan jumlah interaksi Anda
   help - Daftar perintah yang tersedia
   stats - Statistik pengguna (khusus admin)
   broadcast - Kirim pesan massal ke pengguna aktif (khusus admin)
   ```

## 5. Cara Menjalankan Secara Lokal

```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_intermediate
.\.venv\Scripts\Activate.ps1
python bot.py
```

Saat dijalankan pertama kali, folder `data/` dan `logs/` otomatis terbentuk beserta database `data/bot_intermediate.db`.

## 6. Cara Testing Setiap Fitur

### A. Pengujian Otomatis (Unit Test)
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

### B. Pengujian Manual di Telegram
1. **Registrasi (`/start`)**: Jalankan `/start` dari akun biasa dan akun admin. Cek tabel `users` atau lihat pesan konfirmasi registrasi dan role (`user` vs `admin`).
2. **Profil (`/profile`)**: Jalankan `/profile` dan pastikan ID, username, role, waktu registrasi UTC, dan total interaksi tampil akurat.
3. **Validasi Admin (`/stats` & `/broadcast`)**:
   - Uji `/stats` dari akun non-admin: bot harus menolak dengan pesan `Akses ditolak`.
   - Uji `/stats` dari akun admin: bot menampilkan jumlah pengguna aktif, nonaktif, admin, registrasi hari ini, total broadcast, dan total log.
4. **Broadcast (`/broadcast`)**:
   - Kirim `/broadcast Pengumuman uji coba` dari akun admin, atau reply pesan teks lalu ketik `/broadcast`.
   - Jika salah satu akun memblokir bot, cek bahwa laporan akhir mencatat `Dinonaktifkan (blokir bot): 1` dan status user berubah nonaktif di SQLite.
5. **Logging Aktivitas**: Buka `logs/bot_intermediate.log` dan pastikan setiap aksi tercatat rapi.

## 7. Troubleshooting

- **`ADMIN_IDS tidak valid`**: Pastikan `ADMIN_IDS` hanya berisi angka dipisahkan koma tanpa spasi berlebih atau karakter huruf, contoh: `ADMIN_IDS=12345678,87654321`.
- **Admin mendapat pesan akses ditolak**: Pastikan User ID Anda sudah benar di `.env`, lalu restart `python bot.py` karena `.env` dibaca saat startup.
- **`sqlite3.OperationalError: database is locked`**: Pastikan tidak ada aplikasi GUI SQLite yang sedang mengunci transaksi write, dan gunakan path lokal (bukan network share).
- **Rate limit saat broadcast**: Bot otomatis memberi jeda `0.05` detik per pesan dan menangani `RetryAfter`.

## 8. Panduan Deployment ke Ubuntu VPS

1. Siapkan folder terpisah di VPS: `/opt/telegram-bots/bot_intermediate`.
2. Salin seluruh isi `bot_intermediate` (kecuali `.venv`, `.env`, `data/`, `logs/`).
3. Pasang environment dan dependensi:
   ```bash
   cd /opt/telegram-bots/bot_intermediate
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   nano .env
   chmod 600 .env
   ```
4. Buat unit systemd `/etc/systemd/system/bot-intermediate.service`:
   ```ini
   [Unit]
   Description=Telegram Bot Menengah (SQLite + Long Polling)
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=www-data
   WorkingDirectory=/opt/telegram-bots/bot_intermediate
   ExecStart=/opt/telegram-bots/bot_intermediate/.venv/bin/python /opt/telegram-bots/bot_intermediate/bot.py
   Restart=always
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   ```
5. Jalankan dan pantau log:
   ```bash
   sudo chown -R www-data:www-data /opt/telegram-bots/bot_intermediate
   sudo systemctl daemon-reload
   sudo systemctl enable --now bot-intermediate
   sudo journalctl -u bot-intermediate -f
   ```
