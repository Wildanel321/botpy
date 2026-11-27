import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { confirmDeposit, createDeposit, getDb, getMember, upsertMember } from "../src/lib/db.ts";

test("Waste deposit confirmation credits member balance and points", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "waste-next-"));
  const db = getDb(path.join(dir, "waste.db"));
  const m = upsertMember(db, 2001, "Sari", "RT 04");
  const dep = createDeposit(db, m, "PLS", 4, "Antar Sendiri");
  const done = confirmDeposit(db, dep.deposit_code, 5);
  assert.equal(done?.status, "Selesai");
  const updated = getMember(db, 2001);
  assert.equal(updated?.balance_rp, 17500);
  assert.equal(updated?.points, 50);
});
