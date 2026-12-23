import React, { useState } from "react";
import "./ReportCards.css";

const decimal = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const integer = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const dateTime = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "UTC",
});

function formatNumber(value, formatter = decimal, suffix = "") {
  return Number.isFinite(value) ? formatter.format(value) + suffix : "—";
}

function formatDate(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? dateTime.format(date) + " UTC" : "—";
}

function tone(value) {
  return value > 0 ? "positive" : value < 0 ? "negative" : "";
}

function Sparkline({ points, profit }) {
  if (!Array.isArray(points) || points.length < 2 || !points.every(Number.isFinite)) {
    return <div className="report-card-no-curve">Sem curva disponível</div>;
  }

  const width = 280;
  const height = 72;
  const padding = 4;
  const low = Math.min(0, ...points);
  const high = Math.max(0, ...points);
  const range = high - low || 1;
  const y = value => high === low ? height / 2 :
    padding + (high - value) / range * (height - padding * 2);
  const path = points.map((value, index) => {
    const x = padding + index / (points.length - 1) * (width - 2 * padding);
    return [x, y(value)].join(",");
  }).join(" ");

  return <svg className={`report-card-curve ${tone(profit)}`}
      viewBox={`0 0 ${width} ${height}`} role="img"
      aria-label="Curva de lucro acumulado das operações">
    <line className="report-card-zero" x1={padding} y1={y(0)}
      x2={width - padding} y2={y(0)} />
    <polyline points={path} fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
  </svg>;
}

export default function ReportCards({ runs = [], open, create, busy = false }) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState([]);
  const needle = query.trim().toLocaleLowerCase("pt-BR");
  const filtered = runs.filter(run => String(run.name ?? "").toLocaleLowerCase("pt-BR").includes(needle));
  const compared = selected.map(id => runs.find(run => run.id === id)).filter(Boolean);
  function toggle(id) {
    setSelected(current => current.includes(id) ? current.filter(v => v !== id) :
      current.length < 3 ? [...current, id] : current);
  }

  return <section className="report-cards">
    <div className="simple-heading">
      <div>
        <h1>Relatórios</h1>
        <p>Selecione um backtest para conferir os resultados.</p>
      </div>
      <button className="primary" type="button" disabled={busy} onClick={create}>Novo backtest</button>
    </div>
    {runs.length > 0 && <div className="report-cards-toolbar">
      <input type="search" aria-label="Buscar relatório" placeholder="Buscar pelo nome…"
        value={query} onChange={event => setQuery(event.target.value)} />
      <span aria-live="polite">{filtered.length} de {runs.length} backtests</span>
    </div>}
    {compared.length >= 2 && <section className="report-comparison">
      <div className="simple-heading"><h2>Comparação de versões</h2>
        <button type="button" className="plain" onClick={() => setSelected([])}>Limpar comparação</button></div>
      <div className="table-wrap"><table><thead><tr><th>Métrica</th>
        {compared.map(run => <th key={run.id}>{run.name}</th>)}</tr></thead><tbody>
        {[["Lucro líquido", "total_profit_usdc", decimal, " USDC"], ["Operações", "total_bets", integer, ""],
          ["Winrate", "win_rate_pct", decimal, "%"], ["ROI", "roi_pct", decimal, "%"],
          ["Drawdown", "max_drawdown_usdc", decimal, " USDC"]].map(([label, key, formatter, suffix]) =>
          <tr key={key}><th>{label}</th>{compared.map(run =>
            <td key={run.id}>{formatNumber(run.summary?.[key], formatter, suffix)}</td>)}</tr>)}
      </tbody></table></div>
    </section>}
    {filtered.length === 0 ? <div className="report-cards-empty" role="status">
      <strong>{runs.length ? "Nenhum resultado encontrado" : "Nenhum backtest salvo"}</strong>
      <p>{runs.length ? "Tente buscar outro nome." : "Execute um backtest para criar seu primeiro relatório."}</p>
    </div> :
      <div className="report-cards-grid">
        {filtered.map(run => {
          const summary = run.summary ?? {};
          const profit = summary.total_profit_usdc;
          const name = run.name || "Backtest";
          return <article key={run.id} className="report-card">
            <header className="report-card-heading">
              <h2 title={name}>{name}</h2>
              <time dateTime={run.created_at}>{formatDate(run.created_at)}</time>
            </header>
            <div className="report-card-result">
              <span>Lucro líquido</span>
              <strong className={tone(profit)}>{formatNumber(profit, decimal, " USDC")}</strong>
            </div>
            <Sparkline points={run.equity_preview} profit={profit} />
            <dl className="report-card-metrics">
              <div><dt>Greens</dt><dd className="positive">{formatNumber(summary.greens, integer)}</dd></div>
              <div><dt>Reds</dt><dd className="negative">{formatNumber(summary.reds, integer)}</dd></div>
              <div><dt>Operações</dt><dd>{formatNumber(summary.total_bets, integer)}</dd></div>
              <div><dt>Winrate</dt><dd>{formatNumber(summary.win_rate_pct, decimal, "%")}</dd></div>
              <div><dt>ROI</dt><dd className={tone(summary.roi_pct)}>{formatNumber(summary.roi_pct, decimal, "%")}</dd></div>
            </dl>
            <div className="report-card-actions">
              <label><input type="checkbox" checked={selected.includes(run.id)}
                disabled={busy || !run.id || (selected.length >= 3 && !selected.includes(run.id))}
                onChange={() => toggle(run.id)} /> Comparar</label>
              <button type="button" className="report-card-open secondary" disabled={busy || !run.id}
                aria-label={`Abrir relatório ${name}`} onClick={() => open(run.id)}>Abrir relatório</button>
            </div>
          </article>;
        })}
      </div>}
  </section>;
}
