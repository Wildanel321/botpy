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
        <h1>{config.warehouseName}</h1>
        <p className="subtitle">Sistem Manajemen Inventory Barang Elektronik berbasis SQLite lokal.</p>
      </header>
      <section className="grid-metrics" aria-label="Metrik Elektronik">
        <div className="card"><p className="metric-label">Total SKU</p><p className="metric-value">{m.totalSku}</p></div>
        <div className="card"><p className="metric-label">Stok Menipis</p><p className="metric-value">{m.lowStock}</p></div>
        <div className="card"><p className="metric-label">Dalam Servis</p><p className="metric-value">{m.inService}</p></div>
      </section>
      <WebhookConsole endpointPath="/api/telegram/webhook" />
    </main>
  );
}
