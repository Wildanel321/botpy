"use client";
import { useState } from "react";

export default function WebhookConsole({ endpointPath }: { endpointPath: string }) {
  const [publicUrl, setPublicUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [statusKind, setStatusKind] = useState<"idle" | "ok" | "err">("idle");
  const [message, setMessage] = useState("Siap memeriksa health atau mendaftarkan webhook HTTPS.");

  async function handleHealthCheck() {
    setLoading(true); setStatusKind("idle"); setMessage("Memeriksa /api/health...");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal");
      setStatusKind("ok");
      setMessage(`Health OK (${data.service}). Token terkonfigurasi: ${data.configuredToken ? "Ya" : "Belum"}.`);
    } catch (err) {
      setStatusKind("err"); setMessage(err instanceof Error ? err.message : "Error");
    } finally { setLoading(false); }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!publicUrl.trim()) { setStatusKind("err"); setMessage("Masukkan URL HTTPS publik terlebih dahulu."); return; }
    setLoading(true); setStatusKind("idle"); setMessage("Mendaftarkan webhook...");
    try {
      const res = await fetch("/api/telegram/setup-webhook", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ publicBaseUrl: publicUrl.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal setWebhook");
      setStatusKind("ok"); setMessage(`Webhook terdaftar ke ${data.webhookUrl}`);
    } catch (err) {
      setStatusKind("err"); setMessage(err instanceof Error ? err.message : "Error");
    } finally { setLoading(false); }
  }

  return (
    <section className="panel" aria-labelledby="wh-title">
      <h2 id="wh-title">Kontrol Webhook Telegram</h2>
      <p className="subtitle">Endpoint: <code className="inline">POST {endpointPath}</code></p>
      <form onSubmit={handleSubmit}>
        <label htmlFor="pub-url" className="field-label" style={{ marginTop: 14 }}>URL Publik HTTPS</label>
        <div className="form-row">
          <input id="pub-url" type="url" className="text-input" placeholder="https://domain-anda.example.com" value={publicUrl} onChange={(e) => setPublicUrl(e.target.value)} />
          <button type="submit" className="btn btn-primary" disabled={loading}>{loading ? "Memproses..." : "Daftarkan Webhook"}</button>
          <button type="button" className="btn btn-secondary" disabled={loading} onClick={handleHealthCheck}>Cek Health &amp; DB</button>
        </div>
      </form>
      <div role="status" aria-live="polite" className={`status-box ${statusKind === "ok" ? "status-ok" : statusKind === "err" ? "status-err" : ""}`}>{message}</div>
    </section>
  );
}
