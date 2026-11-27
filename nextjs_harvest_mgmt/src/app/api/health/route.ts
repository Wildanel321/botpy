import { NextResponse } from "next/server";
import { getConfig } from "@/lib/config";
import { getDb, getSummary } from "@/lib/db";

export const runtime = "nodejs";

export async function GET(): Promise<NextResponse> {
  const config = getConfig();
  const s = getSummary(getDb(config.dbPath));
  return NextResponse.json({
    ok: true,
    service: "nextjs_harvest_mgmt",
    configuredToken: Boolean(config.botToken && !config.botToken.includes("your_")),
    metrics: s,
  });
}
