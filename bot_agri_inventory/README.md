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
├── ui.py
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

## 3. Fitur & Antarmuka Interaktif

- **Menu Cepat Persisten (`ReplyKeyboardMarkup`)**: Tombol permanen di bawah kolom ketik (`Stok Menipis`, `Semua Stok`, `Kategori Barang`, `Topik & SOP`, `Contoh Tanya`, `Bantuan`, plus `Ringkasan Gudang` dan `Reload KB` untuk admin).
- **Kartu HTML & Gauge Stok (`ui.py`)**: Ringkasan gudang, indikator `[######] AMAN` / `[##----] MENIPIS`, dan detail barang dengan tombol aksi cepat admin (`-5`, `-1`, `+1`, `+5`, `+10`).
- **Browser Kategori & SOP Berhalaman**: Menjelajahi 29+ topik SOP dalam halaman 5 item (`<< Sebelumnya` / `Berikutnya >>`) dengan filter per kategori.
- **Tombol Pertanyaan Terkait**: Setiap jawaban Q&A menyertakan tombol topik terkait dan detail barang agar pengguna bisa lanjut menelusuri tanpa mengetik ulang.
- **Auto-reply chat pribadi & grup**: Membalas pertanyaan teks biasa di private chat, serta mention/reply/awalan `?` di grup.
- `/start`, `/topik`, `/stok [kata_kunci]`, `/menipis`, `/tanya <pertanyaan>`, `/help`.
- **Khusus Admin Gudang (`ADMIN_IDS`)**: `/tambah_stok`, `/keluar_stok`, `/tambah_faq`, dan `/reload_kb`.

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
