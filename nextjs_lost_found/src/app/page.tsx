import WebhookConsole from "@/components/WebhookConsole";
import { getConfig } from "@/lib/config";
import { getDb, getMetrics } from "@/lib/db";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const config = getConfig();
  const m = getMetrics(getDb(config.dbPath));
  return (
    <main className="shell">
      <header className="doc-header">
        <p className="kicker">Model Next.js (Webhook API Route)</p>
        <h1>{config.orgName}</h1>
        <p className="subtitle">Sistem Informasi Pelaporan Pendataan Barang Hilang berbasis SQLite lokal.</p>
      </header>
      <section className="grid-metrics" aria-label="Metrik Laporan">
        <div className="card"><p className="metric-label">Barang Hilang</p><p className="metric-value">{m.lost}</p></div>
        <div className="card"><p className="metric-label">Barang Temuan</p><p className="metric-value">{m.found}</p></div>
        <div className="card"><p className="metric-label">Klaim Masuk</p><p className="metric-value">{m.claims}</p></div>
      </section>
      <WebhookConsole endpointPath="/api/telegram/webhook" />
    </main>
  );
}
