import { NextRequest, NextResponse } from "next/server";
import { getConfig } from "@/lib/config";

export const runtime = "nodejs";

export async function GET(): Promise<NextResponse> {
  const config = getConfig();
  if (!config.botToken) {
    return NextResponse.json({ ok: false, error: "BOT_TOKEN belum diisi di .env" }, { status: 400 });
  }
  const resp = await fetch(`https://api.telegram.org/bot${config.botToken}/getWebhookInfo`);
  const data = await resp.json();
  return NextResponse.json(data, { status: resp.ok ? 200 : 502 });
}

export async function POST(req: NextRequest): Promise<NextResponse> {
  const config = getConfig();
  if (!config.botToken) {
    return NextResponse.json({ ok: false, error: "BOT_TOKEN belum diisi di .env" }, { status: 400 });
  }
  const body = (await req.json().catch(() => ({}))) as { publicBaseUrl?: string };
  const baseUrl = (body.publicBaseUrl ?? "").trim().replace(/\/+$/, "");
  if (!baseUrl.startsWith("https://")) {
    return NextResponse.json(
      { ok: false, error: "URL publik harus diawali https:// (wajib untuk Telegram Webhook)." },
      { status: 400 }
    );
  }

  const webhookUrl = `${baseUrl}/api/telegram/webhook`;
  const payload: Record<string, string> = { url: webhookUrl };
  if (config.webhookSecret) payload.secret_token = config.webhookSecret;

  const resp = await fetch(`https://api.telegram.org/bot${config.botToken}/setWebhook`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  return NextResponse.json({ webhookUrl, telegram: data }, { status: resp.ok ? 200 : 502 });
}
