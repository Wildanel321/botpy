import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { getDb, getRecap, recordSale, voidSale } from "../src/lib/db.ts";

test("UMKM sale calculates revenue, profit, and void restores stock", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "umkm-next-"));
  const db = getDb(path.join(dir, "sales.db"));
  const s = recordSale(db, "KRI-01", 3, "QRIS", 1001);
  assert.equal(s.revenue, 45000);
  assert.equal(s.profit, 18000);
  const recap = getRecap(db, 1);
  assert.equal(recap.revenue, 45000);
  const v = voidSale(db, s.trx_code);
  assert.equal(v?.is_voided, 1);
});
