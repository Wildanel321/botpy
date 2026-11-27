# Bot Rekapitulasi Penjualan UMKM

Bot Telegram independen untuk kasir ringan UMKM, pencatatan omzet dan laba bersih, pengurangan stok otomatis, rekap harian/mingguan/bulanan, serta pembatalan transaksi (`void`).

## Fitur
- `/jual`: Wizard catat penjualan (pilih produk, qty, metode bayar Tunai/QRIS/Transfer).
- `/rekap [1|7|30]`: Rekap omzet, laba bersih, metode bayar, dan 3 produk terlaris.
- `/produk` & `/tambah_produk`: Katalog SKU, HPP, harga jual, dan stok.
- `/riwayat` & `/void`: Histori transaksi dan pembatalan transaksi oleh admin.

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_umkm_sales
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
