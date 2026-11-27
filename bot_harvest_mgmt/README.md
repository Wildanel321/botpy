# Bot Manajemen Hasil Panen

Bot Telegram independen untuk pencatatan hasil panen per blok lahan, klasifikasi grade mutu, kadar air, rekapitulasi tonase, dan pencatatan distribusi panen.

## Fitur
- `/lahan`: Daftar blok lahan dan komoditas.
- `/catat_panen`: Wizard input hasil panen (blok, berat kg, grade A/B/C, kadar air %).
- `/rekap_panen`: Rekap total panen per komoditas, stok sisa, dan sebaran grade.
- `/panen_terbaru`: Daftar batch hasil panen terakhir.
- `/distribusi`: Pengeluaran/penjualan batch panen ke pembeli.

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_harvest_mgmt
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
