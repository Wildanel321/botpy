# Bot Pelaporan Pendataan Barang Hilang

Bot Telegram independen untuk pelaporan barang hilang & temuan, lampiran foto, pencocokan otomatis laporan berlawanan, pencarian, dan klaim kepemilikan.

## Fitur
- `/lapor_hilang` & `/lapor_temuan`: Wizard pelaporan lengkap dengan lampiran foto opsional.
- Auto-matching: Saat laporan baru masuk, sistem otomatis mencocokkan laporan berlawanan tipe pada kategori/kata kunci serupa.
- `/cari_barang <kata>`: Pencarian cepat berdasarkan nama barang, lokasi, kategori, atau kode laporan.
- `/klaim <kode> <bukti>`: Pengajuan klaim kepemilikan ke admin.

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_lost_found
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python bot.py
```
