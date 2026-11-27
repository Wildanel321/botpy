import WebhookConsole from "@/components/WebhookConsole";
import { getConfig } from "@/lib/config";
import { getDb, getSummary } from "@/lib/db";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const config = getConfig();
  const s = getSummary(getDb(config.dbPath));
  return (
    <main className="shell">
      <header className="doc-header">
        <p className="kicker">Model Next.js (Webhook API Route)</p>
        <h1>{config.coopName}</h1>
        <p className="subtitle">Sistem Informasi Manajemen Hasil Panen berbasis SQLite lokal.</p>
      </header>
      <section className="grid-metrics" aria-label="Metrik Panen">
        <div className="card"><p className="metric-label">Blok Lahan</p><p className="metric-value">{s.plotsCount}</p></div>
        <div className="card"><p className="metric-label">Batch Panen</p><p className="metric-value">{s.batchesCount}</p></div>
        <div className="card"><p className="metric-label">Terdistribusi</p><p className="metric-value">{s.soldKg} kg</p></div>
      </section>
      <WebhookConsole endpointPath="/api/telegram/webhook" />
    </main>
  );
}
