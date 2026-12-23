import { test, after } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const server = await createServer({ configFile: false, server: { middlewareMode: true },
  optimizeDeps: { noDiscovery: true, include: [] }, appType: "custom" });
after(() => server.close());
const { default: Form } = await server.ssrLoadModule("/src/BacktestForm.jsx");
const config = {
  name: "Teste", market: "OVER_0_5_HT", side: "BACK", score: "0-0",
  min_minute: 15, max_minute: 30, min_odd: 1.01, max_odd: 100,
  initial_bank: 100, stake: 5, stake_mode: "FIXED_USDC", order_type: "TAKER",
  exit_mode: "SETTLEMENT", exit_minute: 40, stop_loss_pct: 30, take_profit_pct: 30,
  rules: [], rule_groups: [], indicators: {}, teams: [], exclude_teams: [],
  include_leagues: [], exclude_leagues: [],
};
function render(overrides = {}) {
  return renderToStaticMarkup(React.createElement(Form, {
    config: { ...config, ...overrides }, markets: { OVER_0_5_HT: "Over 0.5" },
    catalog: { available_stats: ["minute"], statistics_providers: ["fonte"],
      statistics_fields: { fonte: ["shots"] } },
    setConfig() {}, run() {}, reset() {},
  }));
}
test("mostra o fluxo principal e identifica a limitação de Layback", () => {
  const html = render();
  for (const text of ["Novo backtest", "Mercado e entrada", "Gestão e saída", "Filtros e período",
    "Executar backtest", "Layback · sem histórico de odds disponível"]) assert.ok(html.includes(text), text);
  assert.ok(!html.includes("Grupos de condições (JSON)"));
});
test("mostra campos condicionais e estatísticas da fonte selecionada", () => {
  const html = render({ exit_mode: "MINUTE", statistics_provider: "fonte",
    rules: [{ field: "shots", op: ">=", value: 2 }] });
  assert.ok(html.includes("Minuto de saída"));
  assert.ok(html.includes('value="shots" selected'));
  assert.ok(!render().includes("Minuto de saída"));
});
