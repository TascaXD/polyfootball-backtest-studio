import { test } from "node:test";
import assert from "node:assert/strict";
import { groupedEquity } from "../src/performance.js";

const points = [
  { exit_at: "2026-12-20T23:00:00Z", cumulative_profit: 2 },
  { exit_at: "2026-12-21T01:00:00Z", cumulative_profit: 4 },
  { exit_at: "2026-12-21T10:00:00Z", cumulative_profit: 7 },
  { exit_at: "2027-01-01T10:00:00Z", cumulative_profit: 6 },
];
test("agrupa pelo último resultado observado em UTC", () => {
  assert.deepEqual(groupedEquity(points, "daily").map(p => p.cumulative_profit), [2, 7, 6]);
  assert.deepEqual(groupedEquity(points, "weekly").map(p => p.exit_at), [
    "2026-12-14T00:00:00.000Z", "2026-12-21T00:00:00.000Z", "2026-12-28T00:00:00.000Z",
  ]);
  assert.deepEqual(groupedEquity(points, "monthly").map(p => p.cumulative_profit), [7, 6]);
  assert.equal(points[0].exit_at, "2026-12-20T23:00:00Z");
  assert.equal(groupedEquity(points, "operations"), points);
  assert.deepEqual(groupedEquity([{ exit_at: "inválido" }], "daily"), []);
});
