# Bot Penjadwalan dan Pendaftaran Laundry Kiloan

Bot Telegram independen untuk registrasi member laundry kiloan dan penjadwalan slot cuci harian (`Pagi`, `Siang`, `Sore`) dengan kontrol kapasitas kg per slot.

## Fitur
- `/daftar`: Registrasi nama, nomor HP, dan alamat penjemputan ke SQLite.
- `/jadwal`: Cek sisa kapasitas kg per slot untuk hari ini dan besok.
- `/booking`: Wizard pilih paket kiloan, tanggal, slot waktu, dan berat kg.
- `/tiket`: Lihat riwayat jadwal & pembatalan slot.
- `/admin_jadwal [YYYY-MM-DD]`: Rekap antrean harian dan ubah status (`Dicuci`, `Selesai`) dengan notifikasi otomatis ke pelanggan.

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_laundry_schedule
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
