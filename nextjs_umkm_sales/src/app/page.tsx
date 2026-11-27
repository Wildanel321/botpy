import WebhookConsole from "@/components/WebhookConsole";
import { getConfig } from "@/lib/config";
import { getDb, getRecap } from "@/lib/db";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const config = getConfig();
  const r = getRecap(getDb(config.dbPath), 1);
  return (
    <main className="shell">
      <header className="doc-header">
        <p className="kicker">Model Next.js (Webhook API Route)</p>
        <h1>{config.storeName}</h1>
        <p className="subtitle">Sistem Rekapitulasi Penjualan UMKM berbasis SQLite lokal.</p>
      </header>
      <section className="grid-metrics" aria-label="Metrik Penjualan Hari Ini">
        <div className="card"><p className="metric-label">Transaksi Hari Ini</p><p className="metric-value">{r.trxCount}</p></div>
        <div className="card"><p className="metric-label">Omzet Hari Ini</p><p className="metric-value">Rp {r.revenue.toLocaleString("id-ID")}</p></div>
        <div className="card"><p className="metric-label">Laba Hari Ini</p><p className="metric-value">Rp {r.profit.toLocaleString("id-ID")}</p></div>
      </section>
      <WebhookConsole endpointPath="/api/telegram/webhook" />
    </main>
  );
}
