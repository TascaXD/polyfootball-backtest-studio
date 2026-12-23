import { test, after } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const server = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, ws: false },
  optimizeDeps: { noDiscovery: true, include: [] },
  appType: "custom",
});
after(() => server.close());
const { default: ReportCards } = await server.ssrLoadModule("/src/ReportCards.jsx");
const run = {
  id: "run-1",
  name: "Meu Backtest",
  created_at: "2026-12-18T10:00:00Z",
  summary: {
    total_profit_usdc: 12.5,
    total_bets: 10,
    greens: 6,
    reds: 4,
    win_rate_pct: 60,
    roi_pct: 8.5,
  },
  equity_preview: [0, -2, 5, 12.5],
};

function render(runs, busy = false) {
  return renderToStaticMarkup(React.createElement(ReportCards, {
    runs, busy, open() {}, create() {},
  }));
}

test("exibe resultado, métricas e curva acumulada do registro", () => {
  const html = render([run]);
  for (const label of ["Meu Backtest", "12,50 USDC", "Greens", "Reds", "Operações",
    "60,00%", "8,50%", "Curva de lucro acumulado", "Abrir relatório Meu Backtest"]) {
    assert.ok(html.includes(label), label);
  }
  assert.match(html, /polyline points="[^"]+"/);
  assert.doesNotMatch(html, /Sem curva disponível/);
});

test("distingue relatório legado sem curva e resumo ausente", () => {
  const html = render([{ ...run, summary: undefined, equity_preview: undefined }]);
  assert.match(html, /Sem curva disponível/);
  assert.doesNotMatch(html, /polyline/);
  assert.doesNotMatch(html, /NaN|undefined/);
  assert.match(html, /Abrir relatório Meu Backtest/);
});

test("lista vazia orienta criação e bloqueia ações enquanto ocupado", () => {
  const empty = render([]);
  assert.match(empty, /Nenhum backtest salvo/);
  assert.match(empty, /Novo backtest/);
  assert.doesNotMatch(empty, /Abrir relatório/);
  const busy = render([run], true);
  assert.match(busy, /disabled=""[^>]*>Novo backtest/);
  assert.match(busy, /disabled=""[^>]*>Abrir relatório/);
});
