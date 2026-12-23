export function groupedEquity(points, period) {
  if (period === "operations") return points || [];
  const groups = new Map();
  for (const point of points || []) {
    const date = new Date(point.exit_at);
    if (!Number.isFinite(date.getTime())) continue;
    date.setUTCHours(0, 0, 0, 0);
    if (period === "weekly") date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
    if (period === "monthly") date.setUTCDate(1);
    const key = date.toISOString();
    groups.set(key, { ...point, exit_at: key });
  }
  return [...groups.values()];
}
