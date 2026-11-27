"use client";

import { useState } from "react";

interface Props {
  endpointPath: string;
}

export default function WebhookConsole({ endpointPath }: Props) {
  const [publicUrl, setPublicUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [statusKind, setStatusKind] = useState<"idle" | "ok" | "err">("idle");
  const [message, setMessage] = useState("Siap memeriksa health atau mendaftarkan webhook HTTPS.");

  async function handleHealthCheck() {
    setLoading(true);
    setStatusKind("idle");
    setMessage("Memeriksa endpoint /api/health...");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal memeriksa health");
      setStatusKind("ok");
      setMessage(`Health OK (${data.service}). Token terkonfigurasi: ${data.configuredToken ? "Ya" : "Belum"}.`);
    } catch (err) {
      setStatusKind("err");
      setMessage(err instanceof Error ? err.message : "Gagal memeriksa health");
    } finally {
      setLoading(false);
    }
  }

  async function handleRegisterWebhook(e: React.FormEvent) {
    e.preventDefault();
    if (!publicUrl.trim()) {
      setStatusKind("err");
      setMessage("Masukkan URL publik HTTPS terlebih dahulu (contoh: https://bot-anda.ngrok-free.app).");
      return;
    }
    setLoading(true);
    setStatusKind("idle");
    setMessage("Mendaftarkan webhook ke Telegram API...");
    try {
      const res = await fetch("/api/telegram/setup-webhook", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ publicBaseUrl: publicUrl.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal setWebhook");
      setStatusKind("ok");
      setMessage(`Webhook terdaftar ke ${data.webhookUrl}`);
    } catch (err) {
      setStatusKind("err");
      setMessage(err instanceof Error ? err.message : "Gagal mendaftarkan webhook");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="webhook-heading">
      <h2 id="webhook-heading">Kontrol Webhook Telegram</h2>
      <p className="subtitle">
        Endpoint penerima update: <code className="inline">POST {endpointPath}</code>
      </p>

      <form onSubmit={handleRegisterWebhook}>
        <label htmlFor="public-url" className="field-label" style={{ marginTop: 14 }}>
          URL Publik HTTPS (Vercel / Domain VPS / Ngrok / Cloudflare Tunnel)
        </label>
        <div className="form-row">
          <input
            id="public-url"
            type="url"
            className="text-input"
            placeholder="https://domain-anda.example.com"
            value={publicUrl}
            onChange={(e) => setPublicUrl(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Memproses..." : "Daftarkan Webhook"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={loading}
            onClick={handleHealthCheck}
          >
            Cek Health &amp; DB
          </button>
        </div>
      </form>

      <div
        role="status"
        aria-live="polite"
        className={`status-box ${
          statusKind === "ok" ? "status-ok" : statusKind === "err" ? "status-err" : ""
        }`}
      >
        {message}
      </div>
    </section>
  );
}
