import { NextRequest, NextResponse } from "next/server";
import { createLaundryScheduleBot } from "@/lib/bot";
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
    const bot = createLaundryScheduleBot(config);
    await bot.init();
    await bot.handleUpdate(update);
    return NextResponse.json({ ok: true });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Webhook error";
    return NextResponse.json({ ok: false, error: message }, { status: 500 });
  }
}
