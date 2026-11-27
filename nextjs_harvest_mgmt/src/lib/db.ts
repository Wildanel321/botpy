import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export interface FarmPlot {
  code: string;
  name: string;
  commodity: string;
  area_ha: number;
}

export interface HarvestRecord {
  id: number;
  harvest_code: string;
  plot_code: string;
  commodity: string;
  gross_kg: number;
  remaining_kg: number;
  grade: string;
  moisture_pct: number;
  harvest_date: string;
  recorder_id: number;
}

const DEFAULT_PLOTS: Array<[string, string, string, number]> = [
  ["BLK-A1", "Blok A1 - Sawah Utara", "Padi Inpari 32", 2.5],
  ["BLK-B1", "Blok B1 - Tegalan Timur", "Jagung Hibrida", 1.8],
  ["BLK-C1", "Blok C1 - Kebun Selatan", "Cabai Merah", 0.9],
  ["BLK-D1", "Blok D1 - Lahan Barat", "Kedelai Anjasmoro", 1.2],
];

const conns = new Map<string, DatabaseSync>();

export function getDb(dbPath: string): DatabaseSync {
  const existing = conns.get(dbPath);
  if (existing) return existing;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS plots (
      code TEXT PRIMARY KEY, name TEXT NOT NULL, commodity TEXT NOT NULL, area_ha REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS harvest_records (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      harvest_code TEXT UNIQUE NOT NULL, plot_code TEXT NOT NULL, commodity TEXT NOT NULL,
      gross_kg REAL NOT NULL, remaining_kg REAL NOT NULL, grade TEXT NOT NULL,
      moisture_pct REAL NOT NULL, harvest_date TEXT NOT NULL, recorder_id INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS distributions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      harvest_code TEXT NOT NULL, buyer_name TEXT NOT NULL, qty_kg REAL NOT NULL,
      price_per_kg INTEGER NOT NULL, total_value INTEGER NOT NULL, actor_id INTEGER NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bot_sessions (
      user_id INTEGER PRIMARY KEY, step TEXT NOT NULL, data_json TEXT NOT NULL, updated_at TEXT NOT NULL
    );
  `);
  const cnt = db.prepare("SELECT COUNT(*) AS c FROM plots").get() as { c: number };
  if (Number(cnt.c) === 0) {
    const ins = db.prepare("INSERT INTO plots VALUES (?, ?, ?, ?)");
    for (const p of DEFAULT_PLOTS) ins.run(...p);
  }
  conns.set(dbPath, db);
  return db;
}

function nowIso(): string {
  return new Date().toISOString().slice(0, 19).replace("T", " ");
}

export function getSession(db: DatabaseSync, userId: number): { step: string; data: Record<string, string | number> } | null {
  const row = db.prepare("SELECT step, data_json FROM bot_sessions WHERE user_id = ?").get(userId) as
    | { step: string; data_json: string }
    | undefined;
  return row ? { step: row.step, data: JSON.parse(row.data_json) } : null;
}

export function setSession(
  db: DatabaseSync,
  userId: number,
  state: { step: string; data: Record<string, string | number> } | null
): void {
  if (!state) {
    db.prepare("DELETE FROM bot_sessions WHERE user_id = ?").run(userId);
    return;
  }
  db.prepare(
    `INSERT INTO bot_sessions (user_id, step, data_json, updated_at) VALUES (?, ?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET step = excluded.step, data_json = excluded.data_json, updated_at = excluded.updated_at`
  ).run(userId, state.step, JSON.stringify(state.data), nowIso());
}

export function listPlots(db: DatabaseSync): FarmPlot[] {
  return db.prepare("SELECT * FROM plots ORDER BY code").all() as unknown as FarmPlot[];
}

export function recordHarvest(
  db: DatabaseSync,
  plotCode: string,
  grossKg: number,
  grade: string,
  moisturePct: number,
  recorderId: number
): HarvestRecord {
  const plot = db.prepare("SELECT * FROM plots WHERE upper(code) = upper(?)").get(plotCode.trim()) as
    | FarmPlot
    | undefined;
  if (!plot) throw new Error(`Blok lahan '${plotCode}' tidak ditemukan.`);
  const today = new Date().toISOString().slice(0, 10);
  const res = db
    .prepare(
      `INSERT INTO harvest_records (harvest_code, plot_code, commodity, gross_kg, remaining_kg, grade, moisture_pct, harvest_date, recorder_id)
       VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?)`
    )
    .run(plot.code, plot.commodity, grossKg, grossKg, grade, moisturePct, today, recorderId);
  const id = Number(res.lastInsertRowid);
  const hcode = `PAN-${today.replaceAll("-", "")}-${String(id).padStart(4, "0")}`;
  db.prepare("UPDATE harvest_records SET harvest_code = ? WHERE id = ?").run(hcode, id);
  return db.prepare("SELECT * FROM harvest_records WHERE id = ?").get(id) as unknown as HarvestRecord;
}

export function distributeHarvest(
  db: DatabaseSync,
  harvestCode: string,
  buyerName: string,
  qtyKg: number,
  pricePerKg: number,
  actorId: number
): { updated: HarvestRecord; totalValue: number } {
  const row = db
    .prepare("SELECT * FROM harvest_records WHERE upper(harvest_code) = upper(?)")
    .get(harvestCode.trim()) as HarvestRecord | undefined;
  if (!row) throw new Error(`Kode panen '${harvestCode}' tidak ditemukan.`);
  if (qtyKg <= 0 || qtyKg > row.remaining_kg) {
    throw new Error(`Stok panen tidak mencukupi (tersedia ${row.remaining_kg} kg).`);
  }
  const totalValue = Math.round(qtyKg * pricePerKg);
  db.prepare("UPDATE harvest_records SET remaining_kg = remaining_kg - ? WHERE id = ?").run(qtyKg, row.id);
  db.prepare(
    "INSERT INTO distributions (harvest_code, buyer_name, qty_kg, price_per_kg, total_value, actor_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
  ).run(row.harvest_code, buyerName, qtyKg, pricePerKg, totalValue, actorId, nowIso());
  const updated = db.prepare("SELECT * FROM harvest_records WHERE id = ?").get(row.id) as unknown as HarvestRecord;
  return { updated, totalValue };
}

export function getSummary(db: DatabaseSync) {
  const byCommodity = db
    .prepare("SELECT commodity, COALESCE(SUM(gross_kg), 0) AS total_kg, COALESCE(SUM(remaining_kg), 0) AS stock_kg FROM harvest_records GROUP BY commodity")
    .all() as Array<{ commodity: string; total_kg: number; stock_kg: number }>;
  const sold = db
    .prepare("SELECT COALESCE(SUM(qty_kg), 0) AS sold_kg, COALESCE(SUM(total_value), 0) AS rev FROM distributions")
    .get() as { sold_kg: number; rev: number };
  const plots = db.prepare("SELECT COUNT(*) AS c FROM plots").get() as { c: number };
  const batches = db.prepare("SELECT COUNT(*) AS c FROM harvest_records").get() as { c: number };
  return {
    plotsCount: Number(plots.c),
    batchesCount: Number(batches.c),
    byCommodity,
    soldKg: Number(sold.sold_kg),
    revenue: Number(sold.rev),
  };
}
