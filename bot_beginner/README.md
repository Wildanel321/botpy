# Bot 1: Bot Pemula (Beginner)

Telegram Bot sederhana menggunakan Python dan `python-telegram-bot` dengan metode Long Polling tanpa database.

## 1. Struktur Direktori

```text
bot_beginner/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py
├── docs/
│   └── panduan-bot-beginner.pdf
└── tests/
    └── test_bot.py
```

## 2. Penjelasan File

- `bot.py`: Entry point tunggal yang memuat token dari `.env`, mendaftarkan handler (`/start`, `/help`, `/info`, `/echo`, echo teks biasa, fallback perintah tidak dikenal, error handler), dan menjalankan `run_polling()`.
- `.env.example`: Template variabel lingkungan berisi `BOT_TOKEN`.
- `requirements.txt`: Daftar dependensi Python (`python-telegram-bot`, `python-dotenv`, `pytest`, `pytest-asyncio`).
- `.gitignore`: Mencegah file rahasia (`.env`) dan cache Python masuk ke repository Git.
- `tests/test_bot.py`: Pengujian unit otomatis menggunakan mock async agar semua handler dapat diuji tanpa koneksi internet.

## 3. Panduan Instalasi (Windows 11)

1. Pastikan Python 3.10+ sudah terpasang (`python --version`).
2. Masuk ke folder `bot_beginner`:
   ```powershell
   cd c:\Users\Wildan\Documents\coderr\botpy\bot_beginner
   ```
3. Buat dan aktifkan virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Pasang dependensi:
   ```powershell
   pip install -r requirements.txt
   ```
5. Salin `.env.example` menjadi `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
6. Isi `BOT_TOKEN` pada file `.env` dengan token dari `@BotFather`.

## 4. Panduan Konfigurasi BotFather

1. Buka Telegram dan cari akun resmi `@BotFather`.
2. Kirim `/newbot`.
3. Masukkan nama tampilan bot, misalnya: `Belajar Bot Pemula`.
4. Masukkan username unik berakhiran `bot`, misalnya: `belajar_pemula_123_bot`.
5. Salin API Token yang diberikan lalu tempel ke `BOT_TOKEN=...` di `bot_beginner/.env`.
6. Atur daftar perintah dengan mengirim `/setcommands` ke `@BotFather`, pilih bot Anda, lalu kirim:
   ```text
   start - Menyambut pengguna
   help - Menampilkan daftar bantuan
   info - Informasi teknis bot
   echo - Mengulang pesan teks Anda
   ```

## 5. Cara Menjalankan Secara Lokal

```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_beginner
.\.venv\Scripts\Activate.ps1
python bot.py
```

Jika berhasil, terminal menampilkan log:
`Bot Pemula berjalan dalam mode Long Polling...`

Tekan `Ctrl + C` untuk menghentikan bot.

## 6. Cara Testing Setiap Fitur

### A. Pengujian Otomatis (Unit Test)
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

### B. Pengujian Manual di Telegram
1. `/start`: Bot membalas salam dengan nama depan akun Telegram Anda.
2. `/help`: Bot menampilkan daftar perintah `/start`, `/help`, `/info`, `/echo`.
3. `/info`: Bot membalas nama bot, `@username`, Bot ID, mode `Long Polling`, versi Python, dan versi `python-telegram-bot`.
4. `/echo Halo Dunia`: Bot membalas persis `Halo Dunia`.
5. `/echo` (tanpa argumen): Bot menampilkan contoh format `/echo <teks>`.
6. Kirim teks biasa `Tes pesan`: Bot membalas `Echo: Tes pesan`.
7. Kirim `/perintahngawur`: Bot membalas pesan bahwa perintah tidak dikenali.

## 7. Troubleshooting

- **`RuntimeError: BOT_TOKEN belum dikonfigurasi`**: File `.env` belum dibuat atau masih berisi nilai placeholder. Pastikan `.env` berada satu folder dengan `bot.py`.
- **`Conflict: terminated by other getUpdates request`**: Token yang sama sedang dijalankan di terminal lain atau server lain. Pastikan hanya ada satu proses polling per token.
- **`InvalidToken` / `Unauthorized`**: Token dari BotFather salah salin atau sudah di-revoke lewat `/revoke`. Buat ulang token dan perbarui `.env`.
- **Bot tidak merespons di grup**: Secara default privacy mode BotFather aktif sehingga bot hanya membaca perintah `/...` atau reply. Untuk chat grup penuh, ubah lewat `/setprivacy` di BotFather.

## 8. Panduan Deployment ke Ubuntu VPS

1. Siapkan server Ubuntu (22.04/24.04) dan pasang Python:
   ```bash
   sudo apt update && sudo apt install -y python3 python3-venv python3-pip
   ```
2. Salin folder `bot_beginner` ke `/opt/telegram-bots/bot_beginner`.
3. Buat virtual environment dan pasang paket:
   ```bash
   cd /opt/telegram-bots/bot_beginner
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Buat `.env` dan batasi hak aksesnya:
   ```bash
   cp .env.example .env
   nano .env
   chmod 600 .env
   ```
5. Buat systemd service `/etc/systemd/system/bot-beginner.service`:
   ```ini
   [Unit]
   Description=Telegram Bot Pemula (Long Polling)
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=www-data
   WorkingDirectory=/opt/telegram-bots/bot_beginner
   ExecStart=/opt/telegram-bots/bot_beginner/.venv/bin/python /opt/telegram-bots/bot_beginner/bot.py
   Restart=always
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   ```
6. Aktifkan dan jalankan service:
   ```bash
   sudo chown -R www-data:www-data /opt/telegram-bots/bot_beginner
   sudo systemctl daemon-reload
   sudo systemctl enable --now bot-beginner
   sudo journalctl -u bot-beginner -f
   ```
