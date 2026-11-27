import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

export const PACKAGES: Record<string, { name: string; pricePerKg: number }> = {
  REG: { name: "Reguler Kiloan (2 Hari)", pricePerKg: 7000 },
  KILAT: { name: "Kilat Kiloan (1 Hari)", pricePerKg: 10000 },
  EXP: { name: "Express 6 Jam", pricePerKg: 14000 },
  SETRIKA: { name: "Setrika Kiloan Saja", pricePerKg: 4500 },
};

export const SLOTS: Array<{ code: string; label: string }> = [
  { code: "PAGI", label: "08:00 - 11:00" },
  { code: "SIANG", label: "12:00 - 15:00" },
  { code: "SORE", label: "16:00 - 19:00" },
];

export interface Customer {
  user_id: number;
  full_name: string;
  phone: string;
  address: string;
  registered_at: string;
}

export interface KiloBooking {
  id: number;
  booking_code: string;
  user_id: number;
  customer_name: string;
  phone: string;
  address: string;
  package_code: string;
  package_name: string;
  price_per_kg: number;
  weight_kg: number;
  total_price: number;
  schedule_date: string;
  slot_code: string;
  slot_label: string;
  status: string;
  created_at: string;
}

export interface SessionState {
  step: string;
  data: Record<string, string | number>;
}

const connections = new Map<string, DatabaseSync>();

export function getDb(dbPath: string): DatabaseSync {
  const existing = connections.get(dbPath);
  if (existing) return existing;

  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS customers (
      user_id INTEGER PRIMARY KEY,
      full_name TEXT NOT NULL,
      phone TEXT NOT NULL,
      address TEXT NOT NULL,
      registered_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS kilo_bookings (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      booking_code TEXT UNIQUE NOT NULL,
      user_id INTEGER NOT NULL,
      customer_name TEXT NOT NULL,
      phone TEXT NOT NULL,
      address TEXT NOT NULL,
      package_code TEXT NOT NULL,
      package_name TEXT NOT NULL,
      price_per_kg INTEGER NOT NULL,
      weight_kg REAL NOT NULL,
      total_price INTEGER NOT NULL,
      schedule_date TEXT NOT NULL,
      slot_code TEXT NOT NULL,
      slot_label TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Terjadwal',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bot_sessions (
      user_id INTEGER PRIMARY KEY,
      step TEXT NOT NULL,
      data_json TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
  `);
  connections.set(dbPath, db);
  return db;
}

function nowIso(): string {
  return new Date().toISOString().slice(0, 19).replace("T", " ");
}

export function getSession(db: DatabaseSync, userId: number): SessionState | null {
  const row = db
    .prepare("SELECT step, data_json FROM bot_sessions WHERE user_id = ?")
    .get(userId) as { step: string; data_json: string } | undefined;
  if (!row) return null;
  return { step: row.step, data: JSON.parse(row.data_json) };
}

export function setSession(db: DatabaseSync, userId: number, state: SessionState | null): void {
  if (!state) {
    db.prepare("DELETE FROM bot_sessions WHERE user_id = ?").run(userId);
    return;
  }
  db.prepare(
    `INSERT INTO bot_sessions (user_id, step, data_json, updated_at)
     VALUES (?, ?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET step = excluded.step, data_json = excluded.data_json, updated_at = excluded.updated_at`
  ).run(userId, state.step, JSON.stringify(state.data), nowIso());
}

export function upsertCustomer(
  db: DatabaseSync,
  userId: number,
  fullName: string,
  phone: string,
  address: string
): Customer {
  db.prepare(
    `INSERT INTO customers (user_id, full_name, phone, address, registered_at)
     VALUES (?, ?, ?, ?, ?)
     ON CONFLICT(user_id) DO UPDATE SET full_name = excluded.full_name, phone = excluded.phone, address = excluded.address`
  ).run(userId, fullName, phone, address, nowIso());
  return db.prepare("SELECT * FROM customers WHERE user_id = ?").get(userId) as unknown as Customer;
}

export function getCustomer(db: DatabaseSync, userId: number): Customer | null {
  const row = db.prepare("SELECT * FROM customers WHERE user_id = ?").get(userId);
  return (row as unknown as Customer) ?? null;
}

export function getSlotUsedKg(db: DatabaseSync, scheduleDate: string, slotCode: string): number {
  const row = db
    .prepare(
      "SELECT COALESCE(SUM(weight_kg), 0) AS used FROM kilo_bookings WHERE schedule_date = ? AND slot_code = ? AND status != 'Dibatalkan'"
    )
    .get(scheduleDate, slotCode) as { used: number };
  return Number(row.used);
}

export function createBooking(
  db: DatabaseSync,
  customer: Customer,
  packageCode: string,
  weightKg: number,
  scheduleDate: string,
  slotCode: string,
  slotCapacityKg: number
): KiloBooking {
  const pkg = PACKAGES[packageCode];
  const slot = SLOTS.find((s) => s.code === slotCode);
  if (!pkg || !slot) throw new Error("Paket atau slot tidak valid.");

  const used = getSlotUsedKg(db, scheduleDate, slotCode);
  if (used + weightKg > slotCapacityKg) {
    const sisa = Math.max(0, slotCapacityKg - used);
    throw new Error(`Slot ${slot.label} pada ${scheduleDate} penuh (sisa ${sisa} kg).`);
  }

  const total = Math.round(weightKg * pkg.pricePerKg);
  const res = db
    .prepare(
      `INSERT INTO kilo_bookings (
        booking_code, user_id, customer_name, phone, address,
        package_code, package_name, price_per_kg, weight_kg,
        total_price, schedule_date, slot_code, slot_label, status, created_at
      ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Terjadwal', ?)`
    )
    .run(
      customer.user_id,
      customer.full_name,
      customer.phone,
      customer.address,
      packageCode,
      pkg.name,
      pkg.pricePerKg,
      weightKg,
      total,
      scheduleDate,
      slot.code,
      slot.label,
      nowIso()
    );
  const id = Number(res.lastInsertRowid);
  const bcode = `LKS-${scheduleDate.replaceAll("-", "")}-${String(id).padStart(4, "0")}`;
  db.prepare("UPDATE kilo_bookings SET booking_code = ? WHERE id = ?").run(bcode, id);
  return db.prepare("SELECT * FROM kilo_bookings WHERE id = ?").get(id) as unknown as KiloBooking;
}

export function listUserBookings(db: DatabaseSync, userId: number): KiloBooking[] {
  return db
    .prepare("SELECT * FROM kilo_bookings WHERE user_id = ? ORDER BY id DESC LIMIT 6")
    .all(userId) as unknown as KiloBooking[];
}

export function updateBookingStatus(
  db: DatabaseSync,
  bookingCode: string,
  status: string
): KiloBooking | null {
  const res = db
    .prepare("UPDATE kilo_bookings SET status = ? WHERE upper(booking_code) = upper(?)")
    .run(status, bookingCode.trim());
  if (res.changes === 0) return null;
  return db
    .prepare("SELECT * FROM kilo_bookings WHERE upper(booking_code) = upper(?)")
    .get(bookingCode.trim()) as unknown as KiloBooking;
}

export function getMetrics(db: DatabaseSync): {
  customers: number;
  bookings: number;
  scheduled: number;
} {
  const c = db.prepare("SELECT COUNT(*) AS n FROM customers").get() as { n: number };
  const b = db.prepare("SELECT COUNT(*) AS n FROM kilo_bookings").get() as { n: number };
  const s = db
    .prepare("SELECT COUNT(*) AS n FROM kilo_bookings WHERE status = 'Terjadwal'")
    .get() as { n: number };
  return { customers: Number(c.n), bookings: Number(b.n), scheduled: Number(s.n) };
}
