# Bot Manajemen Inventory Barang Elektronik

Bot Telegram independen untuk inventaris SKU elektronik, pelacakan nomor seri (Serial Number), masa garansi, status servis, dan peringatan stok minimum.

## Fitur
- `/katalog`: Daftar SKU, merek, stok, lokasi rak, harga, dan masa garansi.
- `/cek_sn <SERIAL>`: Lacak status unit fisik dan tanggal berakhir garansi.
- `/servis`: Daftar unit yang sedang diperbaiki.
- `/tambah_unit` & `/keluar_unit`: Input unit masuk atau mutasi status (`Terjual`, `Dipinjam`, `Servis`, `Tersedia`).

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_elec_inventory
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
