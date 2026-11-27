# Bot 5: Bot Laundry (QRIS Static + Teruskan ke WhatsApp Admin)

Telegram Bot independen untuk pemesanan layanan laundry dengan alur order interaktif, pengeluaran gambar **QRIS Static** langsung di dalam chat Telegram, penerusan rincian order otomatis ke **WhatsApp Admin (`wa.me`)**, penyimpanan pesanan di SQLite, serta panel notifikasi admin.

## 1. Struktur Direktori

```text
bot_laundry/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py
├── config.py
├── database.py
├── handlers.py
├── qris_helper.py
├── ui.py
├── assets/              (taruh qris_static.png asli di sini)
├── data/                (dibuat otomatis: laundry.db)
├── logs/                (dibuat otomatis: bot_laundry.log)
└── tests/
    └── test_bot.py
```

## 2. Fitur Utama

1. **Wizard Pemesanan Laundry (`/pesan` atau tombol `Pesan Laundry`)**:
   - Pilih jenis layanan (`Cuci Komplit Reguler`, `Express`, `Cuci Kering Lipat`, `Setrika`, `Bed Cover`, `Cuci Sepatu`).
   - Pilih atau ketik jumlah (`kg` / `pcs` / `pasang`).
   - Pilih `Antar-Jemput Kurir` (dengan input alamat) atau `Drop-off ke Outlet`.
   - Menghasilkan kode order unik (`LDR-YYYYMMDD-XXXX`) dan estimasi total harga.
2. **QRIS Static Langsung di Bot (`/qris` atau tombol `Keluarin QRIS Static`)**:
   - Prioritas 1: Mengirim file gambar QRIS merchant asli jika `assets/qris_static.png` (atau `QRIS_IMAGE_PATH`) tersedia.
   - Prioritas 2: Jika `QRIS_STRING` (payload EMVCo merchant) diisi di `.env`, bot me-render kartu QRIS PNG secara otomatis.
   - Prioritas 3: Jika keduanya belum diisi, bot mengirim QRIS mode demo bertanda merah agar alur bisa langsung diuji.
   - Pelanggan dapat mengirim foto bukti pembayaran di chat untuk langsung diteruskan ke admin Telegram.
3. **Teruskan ke Nomor Admin via WhatsApp (`/wa` atau tombol `Teruskan Order ke WA Admin`)**:
   - Menghasilkan tautan `https://wa.me/<ADMIN_WA_NUMBER>?text=...` yang otomatis mengisi rincian kode order, nama pelanggan, layanan, jumlah, total harga, metode, alamat, dan status pembayaran.
4. **Panel Admin & Notifikasi Real-time (`/admin_orders` atau tombol `Order Masuk (Admin)`)**:
   - Admin menerima notifikasi order baru & foto bukti transfer, serta dapat mengubah status (`Lunas`, `Sedang Dicuci`, `Siap Diambil / Diantar`, `Selesai`) yang otomatis terkirim ke Telegram pelanggan.

## 3. Cara Menjalankan Secara Lokal (Windows 11)

```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_laundry
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env: isi BOT_TOKEN, ADMIN_IDS, ADMIN_WA_NUMBER, dan taruh assets/qris_static.png (atau QRIS_STRING)
python bot.py
```

## 4. Pengujian Otomatis (`pytest`)

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```
