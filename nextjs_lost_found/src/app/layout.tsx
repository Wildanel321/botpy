import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Next.js Webhook | Pelaporan Barang Hilang",
  description: "Panel status dan registrasi webhook Telegram Bot Barang Hilang",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="id"><body>{children}</body></html>;
}
