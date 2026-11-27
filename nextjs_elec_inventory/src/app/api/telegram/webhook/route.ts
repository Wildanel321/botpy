import { NextRequest, NextResponse } from "next/server";
import { createElecInventoryBot } from "@/lib/bot";
import { getConfig } from "@/lib/config";

export const runtime = "nodejs";

export async function POST(req: NextRequest): Promise<NextResponse> {
  const config = getConfig();
  if (config.webhookSecret && (req.headers.get("x-telegram-bot-api-secret-token") ?? "") !== config.webhookSecret) {
    return NextResponse.json({ ok: false, error: "Invalid webhook secret" }, { status: 401 });
  }
  try {
    const bot = createElecInventoryBot(config);
    await bot.init();
    await bot.handleUpdate(await req.json());
    return NextResponse.json({ ok: true });
  } catch (err) {
    return NextResponse.json({ ok: false, error: err instanceof Error ? err.message : "Error" }, { status: 500 });
  }
}
