# Bot Pengelolaan Sampah (Bank Sampah Terpadu)

Bot Telegram independen untuk pendaftaran nasabah Bank Sampah, tarif nilai sampah terpilah, pengajuan setor/penjemputan petugas, penimbangan admin, saldo tabungan Rp & poin, dan statistik sampah terkelola.

## Fitur
- `/daftar_warga`: Registrasi nasabah warga.
- `/harga_sampah`: Daftar jenis sampah (`Plastik`, `Kardus`, `Logam`, `Kaca`, `Organik`, `E-Waste`), harga/kg, dan poin/kg.
- `/setor`: Wizard setor atau minta jemput petugas.
- `/saldo` & `/statistik_sampah`: Buku tabungan saldo/poin & statistik kg terkelola.
- `/admin_sampah`: Konfirmasi timbangan oleh petugas yang langsung mengkreditkan saldo warga.

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_waste_mgmt
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
