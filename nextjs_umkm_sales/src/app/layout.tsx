import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Next.js Webhook | Rekapitulasi Penjualan UMKM",
  description: "Panel status dan registrasi webhook Telegram Bot Penjualan UMKM",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="id"><body>{children}</body></html>;
}
