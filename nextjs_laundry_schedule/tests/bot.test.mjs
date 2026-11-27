import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { createBooking, getDb, getSlotUsedKg, upsertCustomer } from "../src/lib/db.ts";

test("SQLite node:sqlite booking enforces slot capacity", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "lks-next-"));
  const db = getDb(path.join(tmpDir, "test.db"));
  const cust = upsertCustomer(db, 2001, "Rina", "08123", "Jl. Melati 5");
  const b = createBooking(db, cust, "REG", 8, "2026-12-01", "PAGI", 10);
  assert.equal(b.total_price, 56000);
  assert.equal(getSlotUsedKg(db, "2026-12-01", "PAGI"), 8);
  assert.throws(() => createBooking(db, cust, "REG", 5, "2026-12-01", "PAGI", 10));
});
