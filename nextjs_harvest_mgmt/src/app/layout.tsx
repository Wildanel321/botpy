import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Next.js Webhook | Manajemen Hasil Panen",
  description: "Panel status dan registrasi webhook Telegram Bot Manajemen Hasil Panen",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <body>{children}</body>
    </html>
  );
}
