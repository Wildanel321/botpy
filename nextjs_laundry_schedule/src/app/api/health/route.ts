import { NextResponse } from "next/server";
import { getConfig } from "@/lib/config";
import { getDb, getMetrics } from "@/lib/db";

export const runtime = "nodejs";

export async function GET(): Promise<NextResponse> {
  const config = getConfig();
  const db = getDb(config.dbPath);
  const metrics = getMetrics(db);
  return NextResponse.json({
    ok: true,
    service: "nextjs_laundry_schedule",
    configuredToken: Boolean(config.botToken && !config.botToken.includes("your_")),
    metrics,
  });
}
