import { NextResponse } from "next/server";
import { getConfig } from "@/lib/config";
import { getDb, getRecap } from "@/lib/db";

export const runtime = "nodejs";

export async function GET(): Promise<NextResponse> {
  const config = getConfig();
  return NextResponse.json({
    ok: true,
    service: "nextjs_umkm_sales",
    configuredToken: Boolean(config.botToken && !config.botToken.includes("your_")),
    metrics: getRecap(getDb(config.dbPath), 1),
  });
}
