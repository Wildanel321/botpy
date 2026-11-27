# Next.js Model: Sistem Penjadwalan dan Pendaftaran Laundry Kiloan

Model Next.js App Router + Webhook (`grammy` + `node:sqlite`) yang sejajar dengan model Python (`bot_laundry_schedule`).

## Menjalankan Lokal (Windows 11)
```powershell
cd c:\Users\Wildan\Documents\coderr\botpy\nextjs_laundry_schedule
npm install
Copy-Item .env.example .env
# Isi BOT_TOKEN unik dan TELEGRAM_WEBHOOK_SECRET di .env
npm run dev
```

1. Buka `http://localhost:3000` untuk melihat status database dan kontrol webhook.
2. Untuk menguji Webhook secara lokal, ekspos port `3000` memakai `ngrok http 3000` atau Cloudflare Tunnel, lalu masukkan URL `https://...` tersebut pada form di halaman utama untuk mendaftarkan `/api/telegram/webhook` ke Telegram.
3. Jalankan test: `npm test` dan build produksi: `npm run build`.
