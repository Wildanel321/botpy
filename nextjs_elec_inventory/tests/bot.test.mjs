import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { addUnit, getDb, updateUnitStatus } from "../src/lib/db.ts";

test("Electronic inventory tracks serial units and stock deltas", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "elec-next-"));
  const db = getDb(path.join(dir, "elec.db"));
  const { dev, unit } = addUnit(db, "ELC-LPT-01", "SN-LNV-NEW-99", 1001);
  assert.equal(dev.stock, 5);
  assert.equal(unit.status, "Tersedia");
  const after = updateUnitStatus(db, "SN-LNV-NEW-99", "Dipinjam", "Tim Ops", 1001);
  assert.equal(after.dev.stock, 4);
  assert.equal(after.unit.holder, "Tim Ops");
});
