import { test, after } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const server = await createServer({ configFile: false, server: { middlewareMode: true, hmr: false, ws: false },
  optimizeDeps: { noDiscovery: true, include: [] }, appType: "custom" });
after(() => server.close());
const { default: Form, validateForm } = await server.ssrLoadModule("/src/BacktestForm.jsx");
const config = {
  name: "Teste", market: "OVER_0_5_HT", side: "BACK", score: "0-0",
  min_minute: 15, max_minute: 30, min_odd: 1.01, max_odd: 100,
  initial_bank: 100, stake: 5, stake_mode: "FIXED_USDC", order_type: "TAKER",
  exit_mode: "SETTLEMENT", exit_minute: 40, stop_loss_pct: 30, take_profit_pct: 30,
  rules: [], rule_groups: [], indicators: {}, teams: [], exclude_teams: [],
  include_leagues: [], exclude_leagues: [],
  spread_pct: 1, latency_seconds: 5, max_price_age_min: 3, max_state_age_min: 3,
  fee_rate: 0.05, builder_fee_pct: 0, ttl_min: 3, maker_adverse_pct: 0,
};
function render(overrides = {}, initialTab = "entry", capabilities = null) {
  return renderToStaticMarkup(React.createElement(Form, {
    config: { ...config, ...overrides }, markets: { OVER_0_5_HT: "Over 0.5" },
    catalog: { available_stats: ["minute"], statistics_providers: ["fonte"],
      statistics_fields: { fonte: ["shots"] } },
    setConfig() {}, run() {}, reset() {}, initialTab, capabilities,
  }));
}
test("mostra o fluxo principal e identifica a limitação de Layback", () => {
  const html = render();
  for (const text of ["Novo backtest", "Entrada", "Gestão", "Placar", "Estatísticas", "Histórico", "Times e ligas",
    "Saída", "Configurações", "Resumo",
    "Executar backtest", "Layback · sem odds históricas integradas"]) assert.ok(html.includes(text), text);
  assert.ok(!html.includes("Grupos de condições (JSON)"));
});
test("mostra campos condicionais e estatísticas da fonte selecionada", () => {
  const exit = render({ exit_mode: "MINUTE" }, "exit");
  assert.ok(exit.includes("Minuto de saída"));
  assert.ok(!render({}, "exit").includes("Minuto de saída"));
  const html = render({ statistics_provider: "fonte", rules: [{ field: "shots", op: ">=", value: 2 }] },
    "statistics", { categories: [{ id: "statistics", fields: [
      { id: "rules", label: "Condições", status: "partial", detail: "Dados limitados" },
    ] }] });
  assert.ok(html.includes('value="shots" selected'));
  assert.ok(html.includes("Dados limitados"));
});
test("valida campos de abas diferentes antes de executar", () => {
  assert.equal(validateForm(config), null);
  assert.equal(validateForm({ ...config, min_minute: 50, max_minute: 20 }).tab, "entry");
  assert.equal(validateForm({ ...config, score: "errado" }).tab, "score");
  assert.equal(validateForm({ ...config, exit_mode: "MINUTE", exit_minute: null }).tab, "exit");
  assert.equal(validateForm({ ...config, start_date: "2026-12-02", end_date: "2026-12-01" }).tab, "history");
  assert.equal(validateForm({ ...config, rules: [{ field: "minute", op: "between", value: [5, 2] }] }).tab, "statistics");
});
