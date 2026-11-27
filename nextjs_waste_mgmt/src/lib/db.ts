import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export interface WasteType {
  code: string;
  name: string;
  price_per_kg: number;
  points_per_kg: number;
  treatment: string;
}

export interface WasteMember {
  user_id: number;
  full_name: string;
  rt_address: string;
  balance_rp: number;
  points: number;
  total_kg: number;
}

export interface WasteDeposit {
  id: number;
  deposit_code: string;
  user_id: number;
  member_name: string;
  waste_code: string;
  waste_name: string;
  weight_kg: number;
  value_rp: number;
  points_earned: number;
  pickup_mode: string;
  status: string;
  created_at: string;
}

const DEFAULT_WASTE: Array<[string, string, number, number, string]> = [
  ["PLS", "Plastik PET / Botol Bersih", 3500, 10, "Daur Ulang"],
  ["KRD", "Kardus & Kertas Kering", 2200, 6, "Daur Ulang"],
  ["LGM", "Kaleng & Logam Aluminium", 9500, 20, "Daur Ulang"],
  ["KAC", "Botol Kaca Utuh", 1200, 4, "Daur Ulang"],
  ["ORG", "Sampah Organik Terpilah (Kompos)", 500, 5, "Komposting"],
  ["EWS", "Sampah Elektronik (E-Waste)", 6000, 15, "Penanganan Khusus"],
];

const conns = new Map<string, DatabaseSync>();

function nowIso(): string {
  return new Date().toISOString().slice(0, 19).replace("T", " ");
}

export function getDb(dbPath: string): DatabaseSync {
  const existing = conns.get(dbPath);
  if (existing) return existing;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS waste_types (
      code TEXT PRIMARY KEY, name TEXT NOT NULL, price_per_kg INTEGER NOT NULL,
      points_per_kg INTEGER NOT NULL, treatment TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS members (
      user_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, rt_address TEXT NOT NULL,
      balance_rp INTEGER NOT NULL DEFAULT 0, points INTEGER NOT NULL DEFAULT 0, total_kg REAL NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS deposits (
      id INTEGER PRIMARY KEY AUTOINCREMENT, deposit_code TEXT UNIQUE NOT NULL,
      user_id INTEGER NOT NULL, member_name TEXT NOT NULL, waste_code TEXT NOT NULL,
      waste_name TEXT NOT NULL, weight_kg REAL NOT NULL, value_rp INTEGER NOT NULL,
      points_earned INTEGER NOT NULL, pickup_mode TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Menunggu Penimbangan', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bot_sessions (
      user_id INTEGER PRIMARY KEY, step TEXT NOT NULL, data_json TEXT NOT NULL, updated_at TEXT NOT NULL
    );
  `);
  if (Number((db.prepare("SELECT COUNT(*) AS c FROM waste_types").get() as { c: number }).c) === 0) {
    const ins = db.prepare("INSERT INTO waste_types VALUES (?, ?, ?, ?, ?)");
    for (const w of DEFAULT_WASTE) ins.run(...w);
  }
  conns.set(dbPath, db);
  return db;
}

export function getSession(db: DatabaseSync, userId: number): { step: string; data: Record<string, string | number> } | null {
  const row = db.prepare("SELECT step, data_json FROM bot_sessions WHERE user_id = ?").get(userId) as
    | { step: string; data_json: string }
    | undefined;
  return row ? { step: row.step, data: JSON.parse(row.data_json) } : null;
}

export function setSession(db: DatabaseSync, userId: number, state: { step: string; data: Record<string, string | number> } | null): void {
  if (!state) {
    db.prepare("DELETE FROM bot_sessions WHERE user_id = ?").run(userId);
    return;
  }
  db.prepare(
    `INSERT INTO bot_sessions (user_id, step, data_json, updated_at) VALUES (?, ?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET step = excluded.step, data_json = excluded.data_json, updated_at = excluded.updated_at`
  ).run(userId, state.step, JSON.stringify(state.data), nowIso());
}

export function listWasteTypes(db: DatabaseSync): WasteType[] {
  return db.prepare("SELECT * FROM waste_types ORDER BY price_per_kg DESC").all() as unknown as WasteType[];
}

export function upsertMember(db: DatabaseSync, userId: number, fullName: string, rtAddress: string): WasteMember {
  db.prepare(
    `INSERT INTO members (user_id, full_name, rt_address) VALUES (?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET full_name = excluded.full_name, rt_address = excluded.rt_address`
  ).run(userId, fullName, rtAddress);
  return db.prepare("SELECT * FROM members WHERE user_id = ?").get(userId) as unknown as WasteMember;
}

export function getMember(db: DatabaseSync, userId: number): WasteMember | null {
  return (db.prepare("SELECT * FROM members WHERE user_id = ?").get(userId) as unknown as WasteMember) ?? null;
}

export function createDeposit(
  db: DatabaseSync,
  member: WasteMember,
  wasteCode: string,
  weightKg: number,
  pickupMode: string
): WasteDeposit {
  const wt = db.prepare("SELECT * FROM waste_types WHERE upper(code) = upper(?)").get(wasteCode.trim()) as WasteType | undefined;
  if (!wt) throw new Error("Jenis sampah tidak ditemukan.");
  const valRp = Math.round(wt.price_per_kg * weightKg);
  const pts = Math.round(wt.points_per_kg * weightKg);
  const res = db
    .prepare(
      `INSERT INTO deposits (deposit_code, user_id, member_name, waste_code, waste_name, weight_kg, value_rp, points_earned, pickup_mode, status, created_at)
       VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 'Menunggu Penimbangan', ?)`
    )
    .run(member.user_id, member.full_name, wt.code, wt.name, weightKg, valRp, pts, pickupMode, nowIso());
  const id = Number(res.lastInsertRowid);
  const dcode = `SMP-${String(id).padStart(4, "0")}`;
  db.prepare("UPDATE deposits SET deposit_code = ? WHERE id = ?").run(dcode, id);
  return db.prepare("SELECT * FROM deposits WHERE id = ?").get(id) as unknown as WasteDeposit;
}

export function confirmDeposit(db: DatabaseSync, depositCode: string, actualKg?: number): WasteDeposit | null {
  const row = db.prepare("SELECT * FROM deposits WHERE upper(deposit_code) = upper(?)").get(depositCode.trim()) as WasteDeposit | undefined;
  if (!row || row.status === "Selesai") return null;
  const wt = db.prepare("SELECT * FROM waste_types WHERE code = ?").get(row.waste_code) as WasteType | undefined;
  const kg = actualKg ?? row.weight_kg;
  const valRp = wt ? Math.round(wt.price_per_kg * kg) : row.value_rp;
  const pts = wt ? Math.round(wt.points_per_kg * kg) : row.points_earned;
  db.prepare("UPDATE deposits SET weight_kg = ?, value_rp = ?, points_earned = ?, status = 'Selesai' WHERE id = ?").run(kg, valRp, pts, row.id);
  db.prepare("UPDATE members SET balance_rp = balance_rp + ?, points = points + ?, total_kg = total_kg + ? WHERE user_id = ?").run(valRp, pts, kg, row.user_id);
  return db.prepare("SELECT * FROM deposits WHERE id = ?").get(row.id) as unknown as WasteDeposit;
}

export function getEcoStats(db: DatabaseSync) {
  const agg = db
    .prepare("SELECT COUNT(*) AS cnt, COALESCE(SUM(weight_kg), 0) AS total_kg, COALESCE(SUM(value_rp), 0) AS total_rp FROM deposits WHERE status = 'Selesai'")
    .get() as { cnt: number; total_kg: number; total_rp: number };
  const members = db.prepare("SELECT COUNT(*) AS c FROM members").get() as { c: number };
  return {
    memberCount: Number(members.c),
    completedCount: Number(agg.cnt),
    totalKg: Number(agg.total_kg),
    totalRp: Number(agg.total_rp),
  };
}
