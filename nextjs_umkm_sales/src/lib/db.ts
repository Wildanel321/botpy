import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export interface Product {
  sku: string;
  name: string;
  category: string;
  cost_price: number;
  sell_price: number;
  stock: number;
}

export interface SaleRecord {
  id: number;
  trx_code: string;
  sku: string;
  product_name: string;
  qty: number;
  unit_price: number;
  revenue: number;
  profit: number;
  payment_method: string;
  cashier_id: number;
  is_voided: number;
  created_at: string;
}

const DEFAULT_PRODUCTS: Array<[string, string, string, number, number, number]> = [
  ["KRI-01", "Keripik Singkong Balado 200g", "Snack", 9000, 15000, 50],
  ["KOP-02", "Kopi Robusta Bubuk 250g", "Minuman", 22000, 35000, 30],
  ["SBL-03", "Sambal Bawang Botol 150ml", "Kuliner", 12000, 22000, 40],
  ["BTK-04", "Totebag Batik Ecoprint", "Kerajinan", 35000, 65000, 15],
];

const conns = new Map<string, DatabaseSync>();

export function getDb(dbPath: string): DatabaseSync {
  const existing = conns.get(dbPath);
  if (existing) return existing;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS products (
      sku TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
      cost_price INTEGER NOT NULL, sell_price INTEGER NOT NULL, stock INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS sales (
      id INTEGER PRIMARY KEY AUTOINCREMENT, trx_code TEXT UNIQUE NOT NULL, sku TEXT NOT NULL,
      product_name TEXT NOT NULL, qty INTEGER NOT NULL, unit_price INTEGER NOT NULL,
      revenue INTEGER NOT NULL, profit INTEGER NOT NULL, payment_method TEXT NOT NULL,
      cashier_id INTEGER NOT NULL, is_voided INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bot_sessions (
      user_id INTEGER PRIMARY KEY, step TEXT NOT NULL, data_json TEXT NOT NULL, updated_at TEXT NOT NULL
    );
  `);
  const cnt = db.prepare("SELECT COUNT(*) AS c FROM products").get() as { c: number };
  if (Number(cnt.c) === 0) {
    const ins = db.prepare("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)");
    for (const p of DEFAULT_PRODUCTS) ins.run(...p);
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

export function listProducts(db: DatabaseSync): Product[] {
  return db.prepare("SELECT * FROM products ORDER BY category, name").all() as unknown as Product[];
}

export function recordSale(db: DatabaseSync, sku: string, qty: number, paymentMethod: string, cashierId: number): SaleRecord {
  if (qty <= 0) throw new Error("Jumlah harus positif.");
  const p = db.prepare("SELECT * FROM products WHERE upper(sku) = upper(?)").get(sku.trim()) as Product | undefined;
  if (!p) throw new Error(`SKU '${sku}' tidak ditemukan.`);
  if (p.stock < qty) throw new Error(`Stok '${p.name}' kurang (tersedia ${p.stock}).`);
  const revenue = p.sell_price * qty;
  const profit = (p.sell_price - p.cost_price) * qty;
  db.prepare("UPDATE products SET stock = stock - ? WHERE sku = ?").run(qty, p.sku);
  const tag = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  const res = db
    .prepare(
      `INSERT INTO sales (trx_code, sku, product_name, qty, unit_price, revenue, profit, payment_method, cashier_id, is_voided, created_at)
       VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)`
    )
    .run(p.sku, p.name, qty, p.sell_price, revenue, profit, paymentMethod, cashierId, nowIso());
  const id = Number(res.lastInsertRowid);
  const tcode = `TRX-${tag}-${String(id).padStart(4, "0")}`;
  db.prepare("UPDATE sales SET trx_code = ? WHERE id = ?").run(tcode, id);
  return db.prepare("SELECT * FROM sales WHERE id = ?").get(id) as unknown as SaleRecord;
}

export function voidSale(db: DatabaseSync, trxCode: string): SaleRecord | null {
  const row = db.prepare("SELECT * FROM sales WHERE upper(trx_code) = upper(?)").get(trxCode.trim()) as SaleRecord | undefined;
  if (!row || row.is_voided) return null;
  db.prepare("UPDATE sales SET is_voided = 1 WHERE id = ?").run(row.id);
  db.prepare("UPDATE products SET stock = stock + ? WHERE sku = ?").run(row.qty, row.sku);
  return db.prepare("SELECT * FROM sales WHERE id = ?").get(row.id) as unknown as SaleRecord;
}

export function getRecap(db: DatabaseSync, days = 1) {
  const cutoff = new Date(Date.now() - (days - 1) * 86400000).toISOString().slice(0, 10) + " 00:00:00";
  const agg = db
    .prepare(
      "SELECT COUNT(*) AS trx_count, COALESCE(SUM(qty), 0) AS unit_sold, COALESCE(SUM(revenue), 0) AS revenue, COALESCE(SUM(profit), 0) AS profit FROM sales WHERE is_voided = 0 AND created_at >= ?"
    )
    .get(cutoff) as { trx_count: number; unit_sold: number; revenue: number; profit: number };
  const top = db
    .prepare(
      "SELECT product_name, SUM(qty) AS qty_sum, SUM(revenue) AS rev_sum FROM sales WHERE is_voided = 0 AND created_at >= ? GROUP BY product_name ORDER BY qty_sum DESC LIMIT 3"
    )
    .all(cutoff) as Array<{ product_name: string; qty_sum: number; rev_sum: number }>;
  return {
    trxCount: Number(agg.trx_count),
    unitSold: Number(agg.unit_sold),
    revenue: Number(agg.revenue),
    profit: Number(agg.profit),
    topProducts: top,
  };
}
