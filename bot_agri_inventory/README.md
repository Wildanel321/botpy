# Bot 4: Bot Tanya Jawab Inventaris Pertanian (Local Knowledge Auto-Reply)

Telegram Bot independen yang menjawab otomatis pertanyaan seputar inventaris pertanian (pupuk, benih, pestisida, alsintan, dan SOP gudang) dengan fokus utama pada **local knowledge base** (SQLite + JSON TF-IDF) tanpa wajib menggunakan AI cloud, serta dukungan opsional AI ringan lokal (`Ollama` / OpenAI-compatible) jika diinginkan.

## 1. Struktur Direktori

```text
bot_agri_inventory/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py
├── config.py
├── database.py
├── handlers.py
├── knowledge_engine.py
├── knowledge/
│   └── agri_kb.json
├── data/                (dibuat otomatis: agri_inventory.db)
├── logs/                (dibuat otomatis: bot_agri.log)
└── tests/
    └── test_bot.py
```

## 2. Cara Kerja Local Knowledge & Auto-Reply

1. **Intent Inventaris Live (SQLite)**:
   - Pertanyaan seperti *"stok urea sisa berapa?"*, *"benih jagung ada berapa?"*, atau *"barang apa saja yang hampir habis?"* otomatis dicocokkan ke tabel `inventory_items` di SQLite.
2. **Mesin Tanya Jawab TF-IDF Lokal (`knowledge_engine.py`)**:
   - Pertanyaan SOP/teknis seperti *"bagaimana cara simpan pupuk NPK agar tidak menggumpal?"* atau *"aturan FIFO FEFO gudang"* diproses menggunakan tokenisasi Bahasa Indonesia, ekspansi sinonim (`knowledge/agri_kb.json`), dan skor TF-IDF cosine similarity + fuzzy matching.
   - Jika skor kecocokan di bawah `MIN_CONFIDENCE`, bot memberikan daftar topik terdekat yang tersedia di knowledge lokal.
3. **Opsional AI Ringan (`AI_MODE`)**:
   - Default `AI_MODE=none` (100% offline/lokal, nol biaya API).
   - Jika ingin jawaban dirangkai ulang lebih luwes, Anda bisa mengaktifkan `AI_MODE=ollama` (misalnya model kecil `qwen2.5:1.5b` di `http://localhost:11434`) atau `AI_MODE=openai_compat`; AI hanya menerima konteks hasil pencarian lokal agar tidak mengarang fakta stok.

## 3. Fitur & Daftar Perintah

- **Auto-reply chat pribadi**: Cukup kirim pertanyaan teks biasa tanpa `/`.
- **Auto-reply grup**: Membalas jika bot di-mention (`@usernamebot`), di-reply, diawali `?`, atau jika `GROUP_REPLY_ALL=true`.
- `/start` & `/topik`: Menampilkan tombol cepat (`InlineKeyboardMarkup`) untuk cek stok menipis, kategori, dan SOP populer.
- `/stok [kata_kunci]`: Menampilkan seluruh stok atau hasil pencarian nama/kode/kategori barang.
- `/menipis`: Menampilkan item yang jumlahnya `<= min_stock`.
- `/tanya <pertanyaan>`: Memicu pencarian Q&A lokal secara eksplisit.
- **Khusus Admin Gudang (`ADMIN_IDS`)**:
  - `/tambah_stok <KODE> <JUMLAH> [catatan]`: Menambah stok dan mencatat mutasi barang masuk.
  - `/keluar_stok <KODE> <JUMLAH> [catatan]`: Mengurangi stok (mencegah stok minus) dan mencatat pengeluaran.
  - `/tambah_faq <Kategori> | <Pertanyaan> | <kata1,kata2> | <Jawaban>`: Menambah pengetahuan baru langsung dari Telegram tanpa edit kode.
  - `/reload_kb`: Memuat ulang `knowledge/agri_kb.json` tanpa restart bot.

## 4. Instalasi & Menjalankan Lokal (Windows 11)

```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\bot_agri_inventory
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env dan isi BOT_TOKEN dari @BotFather serta ADMIN_IDS Anda
python bot.py
```

## 5. Pengujian Otomatis (`pytest`)

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```
