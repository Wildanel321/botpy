import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { distributeHarvest, getDb, recordHarvest } from "../src/lib/db.ts";

test("Harvest record and distribution update remaining kg", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "panen-next-"));
  const db = getDb(path.join(dir, "harvest.db"));
  const rec = recordHarvest(db, "BLK-A1", 800, "A", 14, 1001);
  assert.ok(rec.harvest_code.startsWith("PAN-"));
  const { updated, totalValue } = distributeHarvest(db, rec.harvest_code, "Bulog", 300, 6500, 1001);
  assert.equal(updated.remaining_kg, 500);
  assert.equal(totalValue, 1950000);
});
