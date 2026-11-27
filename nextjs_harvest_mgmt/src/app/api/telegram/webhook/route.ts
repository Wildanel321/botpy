import { NextRequest, NextResponse } from "next/server";
import { createHarvestBot } from "@/lib/bot";
import { getConfig } from "@/lib/config";

export const runtime = "nodejs";

export async function POST(req: NextRequest): Promise<NextResponse> {
  const config = getConfig();
  if (config.webhookSecret) {
    const headerSecret = req.headers.get("x-telegram-bot-api-secret-token") ?? "";
    if (headerSecret !== config.webhookSecret) {
      return NextResponse.json({ ok: false, error: "Invalid webhook secret" }, { status: 401 });
    }
  }
  try {
    const update = await req.json();
    const bot = createHarvestBot(config);
    await bot.init();
    await bot.handleUpdate(update);
    return NextResponse.json({ ok: true });
  } catch (err) {
    return NextResponse.json(
      { ok: false, error: err instanceof Error ? err.message : "Webhook error" },
      { status: 500 }
    );
  }
}
