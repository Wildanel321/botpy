import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Next.js Webhook | Inventory Barang Elektronik",
  description: "Panel status dan registrasi webhook Telegram Bot Inventory Elektronik",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="id"><body>{children}</body></html>;
}
