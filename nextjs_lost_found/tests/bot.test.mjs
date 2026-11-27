import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { createReport, findMatches, getDb } from "../src/lib/db.ts";

test("Lost & Found auto-matching detects opposite report", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lf-next-"));
  const db = getDb(path.join(dir, "lf.db"));
  const found = createReport(db, "TEMUAN", "Dompet Hitam", "Tas/Dompet", "Kantin", "Ada kartu", "0812", 2001);
  const lost = createReport(db, "HILANG", "Dompet Kulit", "Tas/Dompet", "Parkir", "KTP", "0813", 2002);
  const matches = findMatches(db, lost);
  assert.equal(matches.length, 1);
  assert.equal(matches[0].report_code, found.report_code);
});
