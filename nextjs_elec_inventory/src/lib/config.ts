import path from "node:path";

export interface BotConfig {
  botToken: string;
  webhookSecret: string;
  adminIds: Set<number>;
  warehouseName: string;
  dbPath: string;
}

export function getConfig(): BotConfig {
  const adminIds = new Set<number>();
  for (const part of (process.env.ADMIN_IDS ?? "").split(",")) {
    const cleaned = part.trim();
    if (/^-?\d+$/.test(cleaned)) adminIds.add(Number(cleaned));
  }
  const dbRaw = (process.env.DB_PATH ?? "data/elec_inventory.db").trim();
  const dbPath = path.isAbsolute(dbRaw)
    ? dbRaw
    : path.join(/*turbopackIgnore: true*/ process.cwd(), dbRaw);
  return {
    botToken: (process.env.BOT_TOKEN ?? "").trim(),
    webhookSecret: (process.env.TELEGRAM_WEBHOOK_SECRET ?? "").trim(),
    adminIds,
    warehouseName: (process.env.WAREHOUSE_NAME ?? "Gudang Elektronik Utama").trim(),
    dbPath,
  };
}
