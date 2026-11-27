import path from "node:path";

export interface BotConfig {
  botToken: string;
  webhookSecret: string;
  adminIds: Set<number>;
  laundryName: string;
  slotCapacityKg: number;
  dbPath: string;
}

export function getConfig(): BotConfig {
  const rawToken = (process.env.BOT_TOKEN ?? "").trim();
  const rawAdmins = (process.env.ADMIN_IDS ?? "").trim();
  const adminIds = new Set<number>();
  for (const part of rawAdmins.split(",")) {
    const cleaned = part.trim();
    if (/^-?\d+$/.test(cleaned)) adminIds.add(Number(cleaned));
  }

  const dbRaw = (process.env.DB_PATH ?? "data/laundry_schedule.db").trim();
  const dbPath = path.isAbsolute(dbRaw)
    ? dbRaw
    : path.join(/*turbopackIgnore: true*/ process.cwd(), dbRaw);

  return {
    botToken: rawToken,
    webhookSecret: (process.env.TELEGRAM_WEBHOOK_SECRET ?? "").trim(),
    adminIds,
    laundryName: (process.env.LAUNDRY_NAME ?? "Kiloan Terjadwal Express").trim(),
    slotCapacityKg: Number(process.env.SLOT_CAPACITY_KG ?? "50") || 50,
    dbPath,
  };
}
