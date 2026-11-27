import WebhookConsole from "@/components/WebhookConsole";
import { getConfig } from "@/lib/config";
import { getDb, getMetrics } from "@/lib/db";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const config = getConfig();
  const db = getDb(config.dbPath);
  const metrics = getMetrics(db);

  return (
    <main className="shell">
      <header className="doc-header">
        <p className="kicker">Model Next.js (Webhook API Route)</p>
        <h1>{config.laundryName}</h1>
        <p className="subtitle">
          Sistem Penjadwalan dan Pendaftaran Laundry Kiloan dengan penyimpanan SQLite lokal.
        </p>
      </header>

      <section className="grid-metrics" aria-label="Metrik Database Saat Ini">
        <div className="card">
          <p className="metric-label">Member Terdaftar</p>
          <p className="metric-value">{metrics.customers}</p>
        </div>
        <div className="card">
          <p className="metric-label">Total Booking</p>
          <p className="metric-value">{metrics.bookings}</p>
        </div>
        <div className="card">
          <p className="metric-label">Antrean Terjadwal</p>
          <p className="metric-value">{metrics.scheduled}</p>
        </div>
      </section>

      <WebhookConsole endpointPath="/api/telegram/webhook" />

      <section className="panel" aria-labelledby="cmd-heading">
        <h2 id="cmd-heading">Daftar Perintah Bot</h2>
        <ul>
          <li><code className="inline">/start</code>: Status registrasi member dan menu inline</li>
          <li><code className="inline">/daftar</code>: Registrasi nama, no HP, dan alamat penjemputan</li>
          <li><code className="inline">/jadwal</code>: Cek sisa kuota kg slot Pagi, Siang, dan Sore</li>
          <li><code className="inline">/booking</code>: Penjadwalan cucian kiloan</li>
          <li><code className="inline">/tiket</code>: Lihat dan batalkan jadwal</li>
        </ul>
      </section>
    </main>
  );
}
