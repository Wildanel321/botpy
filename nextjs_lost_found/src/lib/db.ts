import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export const CATEGORIES = ["Elektronik", "Dokumen", "Tas/Dompet", "Kunci", "Kendaraan", "Lainnya"];

export interface LostFoundReport {
  id: number;
  report_code: string;
  report_type: string;
  item_name: string;
  category: string;
  location: string;
  description: string;
  contact: string;
  photo_file_id: string | null;
  reporter_id: number;
  status: string;
  created_at: string;
}

const conns = new Map<string, DatabaseSync>();

export function getDb(dbPath: string): DatabaseSync {
  const existing = conns.get(dbPath);
  if (existing) return existing;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS reports (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      report_code TEXT UNIQUE NOT NULL, report_type TEXT NOT NULL, item_name TEXT NOT NULL,
      category TEXT NOT NULL, location TEXT NOT NULL, description TEXT NOT NULL,
      contact TEXT NOT NULL, photo_file_id TEXT, reporter_id INTEGER NOT NULL,
      status TEXT NOT NULL DEFAULT 'Terbuka', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS claims (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      report_code TEXT NOT NULL, claimant_id INTEGER NOT NULL, proof_note TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Menunggu Verifikasi', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bot_sessions (
      user_id INTEGER PRIMARY KEY, step TEXT NOT NULL, data_json TEXT NOT NULL, updated_at TEXT NOT NULL
    );
  `);
  conns.set(dbPath, db);
  return db;
}

function nowIso(): string {
  return new Date().toISOString().slice(0, 19).replace("T", " ");
}

export function getSession(db: DatabaseSync, userId: number): { step: string; data: Record<string, string> } | null {
  const row = db.prepare("SELECT step, data_json FROM bot_sessions WHERE user_id = ?").get(userId) as
    | { step: string; data_json: string }
    | undefined;
  return row ? { step: row.step, data: JSON.parse(row.data_json) } : null;
}

export function setSession(db: DatabaseSync, userId: number, state: { step: string; data: Record<string, string> } | null): void {
  if (!state) {
    db.prepare("DELETE FROM bot_sessions WHERE user_id = ?").run(userId);
    return;
  }
  db.prepare(
    `INSERT INTO bot_sessions (user_id, step, data_json, updated_at) VALUES (?, ?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET step = excluded.step, data_json = excluded.data_json, updated_at = excluded.updated_at`
  ).run(userId, state.step, JSON.stringify(state.data), nowIso());
}

export function createReport(
  db: DatabaseSync,
  reportType: string,
  itemName: string,
  category: string,
  location: string,
  description: string,
  contact: string,
  reporterId: number,
  photoFileId: string | null = null
): LostFoundReport {
  const prefix = reportType === "HILANG" ? "HLG" : "TMN";
  const res = db
    .prepare(
      `INSERT INTO reports (report_code, report_type, item_name, category, location, description, contact, photo_file_id, reporter_id, status, created_at)
       VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 'Terbuka', ?)`
    )
    .run(reportType, itemName, category, location, description, contact, photoFileId, reporterId, nowIso());
  const id = Number(res.lastInsertRowid);
  const code = `${prefix}-${String(id).padStart(4, "0")}`;
  db.prepare("UPDATE reports SET report_code = ? WHERE id = ?").run(code, id);
  return db.prepare("SELECT * FROM reports WHERE id = ?").get(id) as unknown as LostFoundReport;
}

export function findMatches(db: DatabaseSync, report: LostFoundReport): LostFoundReport[] {
  const opposite = report.report_type === "HILANG" ? "TEMUAN" : "HILANG";
  const words = report.item_name
    .toLowerCase()
    .split(/\s+/)
    .filter((w) => w.length >= 3);
  const rows = db
    .prepare("SELECT * FROM reports WHERE report_type = ? AND status = 'Terbuka' ORDER BY id DESC")
    .all(opposite) as unknown as LostFoundReport[];
  return rows
    .filter((r) => {
      const hay = `${r.item_name} ${r.description} ${r.location}`.toLowerCase();
      return r.category === report.category && (words.length === 0 || words.some((w) => hay.includes(w)));
    })
    .slice(0, 5);
}

export function searchReports(db: DatabaseSync, query = "", reportType?: string): LostFoundReport[] {
  const clauses = ["1=1"];
  const params: string[] = [];
  if (reportType) {
    clauses.push("report_type = ?");
    params.push(reportType);
  }
  if (query.trim()) {
    const q = `%${query.trim().toLowerCase()}%`;
    clauses.push("(lower(item_name) LIKE ? OR lower(location) LIKE ? OR lower(report_code) LIKE ?)");
    params.push(q, q, q);
  }
  return db
    .prepare(`SELECT * FROM reports WHERE ${clauses.join(" AND ")} ORDER BY id DESC LIMIT 8`)
    .all(...params) as unknown as LostFoundReport[];
}

export function addClaim(db: DatabaseSync, reportCode: string, claimantId: number, proof: string): boolean {
  const rep = db.prepare("SELECT 1 FROM reports WHERE upper(report_code) = upper(?)").get(reportCode.trim());
  if (!rep) return false;
  db.prepare("INSERT INTO claims (report_code, claimant_id, proof_note, status, created_at) VALUES (?, ?, ?, 'Menunggu Verifikasi', ?)").run(
    reportCode.trim().toUpperCase(),
    claimantId,
    proof.slice(0, 400),
    nowIso()
  );
  return true;
}

export function getMetrics(db: DatabaseSync) {
  const h = db.prepare("SELECT COUNT(*) AS c FROM reports WHERE report_type = 'HILANG'").get() as { c: number };
  const t = db.prepare("SELECT COUNT(*) AS c FROM reports WHERE report_type = 'TEMUAN'").get() as { c: number };
  const c = db.prepare("SELECT COUNT(*) AS c FROM claims").get() as { c: number };
  return { lost: Number(h.c), found: Number(t.c), claims: Number(c.c) };
}
