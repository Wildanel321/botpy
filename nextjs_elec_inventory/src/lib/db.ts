import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export interface DeviceSKU {
  sku: string;
  name: string;
  brand: string;
  category: string;
  unit_price: number;
  stock: number;
  min_stock: number;
  location: string;
  warranty_months: number;
}

export interface SerialUnit {
  serial_no: string;
  sku: string;
  status: string;
  holder: string;
  warranty_until: string;
  updated_at: string;
}

const DEFAULT_DEVICES: Array<[string, string, string, string, number, number, number, string, number]> = [
  ["ELC-LPT-01", "Laptop ThinkPad L14 Gen 4", "Lenovo", "Laptop", 12500000, 4, 2, "Rak A1", 12],
  ["ELC-MON-02", "Monitor IPS 24 Inch FHD", "Dell", "Monitor", 2400000, 2, 3, "Rak A2", 24],
  ["ELC-RTR-03", "Router Dual Band Gigabit", "MikroTik", "Jaringan", 950000, 6, 2, "Rak B1", 12],
  ["ELC-UPS-04", "UPS 1200VA Sinewave", "APC", "Daya", 1850000, 1, 2, "Rak C1", 24],
];

const DEFAULT_SERIALS: Array<[string, string, string, string, string]> = [
  ["SN-LNV-2026-001", "ELC-LPT-01", "Tersedia", "Gudang", "2027-11-27"],
  ["SN-LNV-2026-002", "ELC-LPT-01", "Servis", "Teknisi Andi", "2027-11-27"],
  ["SN-DEL-2026-010", "ELC-MON-02", "Tersedia", "Gudang", "2028-11-27"],
  ["SN-MTK-2026-021", "ELC-RTR-03", "Tersedia", "Gudang", "2027-11-27"],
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
    CREATE TABLE IF NOT EXISTS devices (
      sku TEXT PRIMARY KEY, name TEXT NOT NULL, brand TEXT NOT NULL, category TEXT NOT NULL,
      unit_price INTEGER NOT NULL, stock INTEGER NOT NULL DEFAULT 0, min_stock INTEGER NOT NULL DEFAULT 1,
      location TEXT NOT NULL, warranty_months INTEGER NOT NULL DEFAULT 12
    );
    CREATE TABLE IF NOT EXISTS serial_units (
      serial_no TEXT PRIMARY KEY, sku TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Tersedia',
      holder TEXT NOT NULL DEFAULT 'Gudang', warranty_until TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS stock_logs (
      id INTEGER PRIMARY KEY AUTOINCREMENT, sku TEXT NOT NULL, serial_no TEXT,
      action TEXT NOT NULL, delta INTEGER NOT NULL, actor_id INTEGER NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL
    );
  `);
  if (Number((db.prepare("SELECT COUNT(*) AS c FROM devices").get() as { c: number }).c) === 0) {
    const ins = db.prepare("INSERT INTO devices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)");
    for (const d of DEFAULT_DEVICES) ins.run(...d);
  }
  if (Number((db.prepare("SELECT COUNT(*) AS c FROM serial_units").get() as { c: number }).c) === 0) {
    const ins = db.prepare("INSERT INTO serial_units VALUES (?, ?, ?, ?, ?, ?)");
    const now = nowIso();
    for (const s of DEFAULT_SERIALS) ins.run(...s, now);
  }
  conns.set(dbPath, db);
  return db;
}

export function listDevices(db: DatabaseSync, lowOnly = false): DeviceSKU[] {
  const sql = lowOnly ? "SELECT * FROM devices WHERE stock <= min_stock ORDER BY stock ASC" : "SELECT * FROM devices ORDER BY category, name";
  return db.prepare(sql).all() as unknown as DeviceSKU[];
}

export function getSerial(db: DatabaseSync, serialNo: string): SerialUnit | null {
  return (db.prepare("SELECT * FROM serial_units WHERE upper(serial_no) = upper(?)").get(serialNo.trim()) as unknown as SerialUnit) ?? null;
}

export function listSerialsByStatus(db: DatabaseSync, status: string): SerialUnit[] {
  return db.prepare("SELECT * FROM serial_units WHERE lower(status) = lower(?) ORDER BY updated_at DESC").all(status) as unknown as SerialUnit[];
}

export function addUnit(db: DatabaseSync, sku: string, serialNo: string, actorId: number): { dev: DeviceSKU; unit: SerialUnit } {
  const dev = db.prepare("SELECT * FROM devices WHERE upper(sku) = upper(?)").get(sku.trim()) as DeviceSKU | undefined;
  if (!dev) throw new Error(`SKU '${sku}' tidak ditemukan.`);
  if (getSerial(db, serialNo)) throw new Error(`Serial '${serialNo}' sudah terdaftar.`);
  const warrantyUntil = new Date(Date.now() + dev.warranty_months * 30 * 86400000).toISOString().slice(0, 10);
  const now = nowIso();
  const sn = serialNo.trim().toUpperCase();
  db.prepare("INSERT INTO serial_units VALUES (?, ?, 'Tersedia', 'Gudang', ?, ?)").run(sn, dev.sku, warrantyUntil, now);
  db.prepare("UPDATE devices SET stock = stock + 1 WHERE sku = ?").run(dev.sku);
  db.prepare("INSERT INTO stock_logs (sku, serial_no, action, delta, actor_id, note, created_at) VALUES (?, ?, 'MASUK', 1, ?, 'Unit masuk', ?)").run(dev.sku, sn, actorId, now);
  return {
    dev: db.prepare("SELECT * FROM devices WHERE sku = ?").get(dev.sku) as unknown as DeviceSKU,
    unit: getSerial(db, sn)!,
  };
}

export function updateUnitStatus(db: DatabaseSync, serialNo: string, newStatus: string, holder: string, actorId: number): { dev: DeviceSKU; unit: SerialUnit } {
  const unit = getSerial(db, serialNo);
  if (!unit) throw new Error(`Serial '${serialNo}' tidak ditemukan.`);
  let delta = 0;
  if (unit.status === "Tersedia" && ["Terjual", "Dipinjam", "Servis"].includes(newStatus)) delta = -1;
  else if (["Dipinjam", "Servis"].includes(unit.status) && newStatus === "Tersedia") delta = 1;
  const now = nowIso();
  db.prepare("UPDATE serial_units SET status = ?, holder = ?, updated_at = ? WHERE serial_no = ?").run(newStatus, holder, now, unit.serial_no);
  if (delta !== 0) db.prepare("UPDATE devices SET stock = stock + ? WHERE sku = ?").run(delta, unit.sku);
  db.prepare("INSERT INTO stock_logs (sku, serial_no, action, delta, actor_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)").run(unit.sku, unit.serial_no, newStatus.toUpperCase(), delta, actorId, holder, now);
  return {
    dev: db.prepare("SELECT * FROM devices WHERE sku = ?").get(unit.sku) as unknown as DeviceSKU,
    unit: getSerial(db, unit.serial_no)!,
  };
}

export function getMetrics(db: DatabaseSync) {
  return {
    totalSku: listDevices(db, false).length,
    lowStock: listDevices(db, true).length,
    inService: listSerialsByStatus(db, "Servis").length,
  };
}
