import { NextResponse } from "next/server";
import { getConfig } from "@/lib/config";
import { getDb, getMetrics } from "@/lib/db";

export const runtime = "nodejs";

export async function GET(): Promise<NextResponse> {
  const config = getConfig();
  return NextResponse.json({
    ok: true,
    service: "nextjs_lost_found",
    configuredToken: Boolean(config.botToken && !config.botToken.includes("your_")),
    metrics: getMetrics(getDb(config.dbPath)),
  });
}
