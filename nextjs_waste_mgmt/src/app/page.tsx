import WebhookConsole from "@/components/WebhookConsole";
import { getConfig } from "@/lib/config";
import { getDb, getEcoStats } from "@/lib/db";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const config = getConfig();
  const s = getEcoStats(getDb(config.dbPath));
  return (
    <main className="shell">
      <header className="doc-header">
        <p className="kicker">Model Next.js (Webhook API Route)</p>
        <h1>{config.facilityName}</h1>
        <p className="subtitle">Sistem Pengelolaan Sampah berbasis SQLite lokal.</p>
      </header>
      <section className="grid-metrics" aria-label="Metrik Sampah">
        <div className="card"><p className="metric-label">Warga Terdaftar</p><p className="metric-value">{s.memberCount}</p></div>
        <div className="card"><p className="metric-label">Sampah Terkelola</p><p className="metric-value">{s.totalKg} kg</p></div>
        <div className="card"><p className="metric-label">Total Tabungan</p><p className="metric-value">Rp {s.totalRp.toLocaleString("id-ID")}</p></div>
      </section>
      <WebhookConsole endpointPath="/api/telegram/webhook" />
    </main>
  );
}
