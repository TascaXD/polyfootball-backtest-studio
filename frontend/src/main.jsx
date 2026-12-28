import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import BacktestForm from "./BacktestForm";
import PregamePanel from "./PregamePanel";
import ReportCards from "./ReportCards";
import { groupedEquity } from "./performance";

const DEFAULT = {
  name: "Over 0.5 HT · controle",
  market: "OVER_0_5_HT",
  side: "BACK",
  min_minute: 15,
  max_minute: 30,
  score: "0-0",
  min_odd: 1.01,
  max_odd: 100,
  start_date: "",
  end_date: "",
  teams: [],
  exclude_teams: [],
  limit_games: null,
  order_type: "TAKER",
  ttl_min: 3,
  latency_seconds: 5,
  max_price_age_min: 3,
  max_state_age_min: 3,
  spread_pct: 1,
  maker_adverse_pct: 0,
  min_policy: "REJECT",
  builder_fee_pct: 0,
  fee_rate: 0.05,
  initial_bank: 100,
  stake: 5,
  stake_mode: "FIXED_USDC",
  stop_red_daily: null,
  exit_mode: "SETTLEMENT",
  exit_minute: 40,
  stop_loss_pct: 30,
  take_profit_pct: 30,
  indicators: {},
  statistics_provider: null,
  rules: [],
  rule_groups: [],
  include_leagues: [],
  exclude_leagues: [],
};
const MARKETS = {
  MATCH_ODDS_HOME: "Vitória mandante",
  MATCH_ODDS_DRAW: "Empate",
  MATCH_ODDS_AWAY: "Vitória visitante",
  ...Object.fromEntries(
    [
      ["FT", 9, "jogo"],
      ["HT", 3, "1º tempo"],
      ["2H", 3, "2º tempo"],
    ].flatMap(([key, count, label]) =>
      Array.from({ length: count }, (_, n) => [
        `OVER_${n}_5_${key}`,
        `Over ${n}.5 · ${label}`,
      ]),
    ),
  ),
};
const marketOptions = (catalog) =>
  catalog?.markets?.length
    ? Object.fromEntries(
        catalog.markets.map((key) => [key, MARKETS[key] || key]),
      )
    : MARKETS;
const DIMENSIONS = {
  entry_day_brt: "Dia da entrada · BRT",
  entry_hour_brt: "Hora da entrada · BRT",
  entry_weekday_brt: "Dia da semana · BRT",
  odd: "Odds",
  minute: "Minuto",
  score: "Placar",
  league: "Competição",
  home_team: "Mandante",
  away_team: "Visitante",
  game: "Partida",
  market: "Mercado",
  selection: "Seleção",
  price_source: "Fonte do preço",
  execution: "Execução",
};
const labels = {
  games: "Jogos",
  contracts: "Contratos",
  signals: "Sinais",
  unfilled: "Sem preenchimento",
  exit_unfilled: "Saídas não executadas",
  min_rejected: "Mínimo de ordem",
  bank_rejected: "Banca insuficiente",
  volume_rejected: "Volume negociado insuficiente",
  adverse_rejected: "Cenário adverso",
  preview_selected: "Operações na prévia",
  preview_original_operations: "Operações originais",
};
const exitLabels = {
  SETTLEMENT: "Liquidação",
  SETTLEMENT_EXIT_NOT_EXECUTED: "Liquidação · saída não executada",
  SETTLEMENT_RULE_NOT_TRIGGERED: "Liquidação · regra não acionada",
  MINUTE: "Saída por minuto",
  GOAL: "Saída após gol",
  STOP: "Stop gain/loss",
};
const num = (n, digits = 2) =>
  Number.isFinite(Number(n)) && n !== null && n !== ""
    ? Number(n).toLocaleString("pt-BR", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
    : "—";
const pct = (n) => `${num(n)}%`;
const money = (n) => `${num(n)} USDC`;
const tone = (n) =>
  Number(n) > 0 ? "positive" : Number(n) < 0 ? "negative" : "";
const day = (t) =>
  t ? new Date(t).toLocaleDateString("pt-BR", { timeZone: "UTC" }) : "—";
const time = (t) =>
  t
    ? new Date(t).toLocaleString("pt-BR", {
        timeZone: "UTC",
        dateStyle: "short",
        timeStyle: "short",
      })
    : "—";

async function api(route, body) {
  const response = await fetch(
    `/api${route}`,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await response.json();
  if (!response.ok) {
    const message = Array.isArray(data.detail)
      ? data.detail.map((d) => `${d.loc?.at(-1) || ""} ${d.msg}`).join("; ")
      : data.detail;
    throw new Error(message || `Erro HTTP ${response.status}`);
  }
  return data;
}
function Field({ label, children, full }) {
  return (
    <label className={`field ${full ? "full" : ""}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}
function Empty({ title, text, action }) {
  return (
    <div className="empty">
      <div className="empty-mark">▥</div>
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  );
}
function Panel({ title, right, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-head">
        <h2>{title}</h2>
        {right}
      </header>
      {children}
    </section>
  );
}
function Value({ value, currency = false, percent = false }) {
  return (
    <span className={tone(value)}>
      {currency ? money(value) : percent ? pct(value) : num(value)}
    </span>
  );
}
function intersectFilters(previous, next) {
  if (previous === undefined) return next;
  const a =
    previous !== null &&
    typeof previous === "object" &&
    !Array.isArray(previous)
      ? previous
      : { values: Array.isArray(previous) ? previous : [previous] };
  const b =
    next !== null && typeof next === "object" && !Array.isArray(next)
      ? next
      : { values: Array.isArray(next) ? next : [next] };
  const merged = {};
  if (a.min !== undefined || b.min !== undefined)
    merged.min = Math.max(a.min ?? -Infinity, b.min ?? -Infinity);
  if (a.max !== undefined || b.max !== undefined)
    merged.max = Math.min(a.max ?? Infinity, b.max ?? Infinity);
  if (a.values || b.values)
    merged.values =
      a.values && b.values
        ? a.values.filter((v) => b.values.includes(v))
        : a.values || b.values;
  return merged;
}

function Curve({
  points,
  valueKey = "cumulative_profit",
  name = "Lucro acumulado",
  dateKey = "exit_at",
  color = "#44d6a1",
  baseline = true,
}) {
  const chartRef = useRef(null);
  const [width, setWidth] = useState(700);
  const hasPoints = Boolean(points?.length);
  useEffect(() => {
    const element = chartRef.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.max(240, Math.round(entry.contentRect.width))));
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasPoints]);
  if (!points?.length)
    return <div className="no-chart">Nenhuma observação disponível.</div>;
  const values = points.map((p) => p[valueKey] == null ? NaN : Number(p[valueKey]));
  const clean = values.filter(Number.isFinite);
  if (!clean.length)
    return <div className="no-chart">Nenhuma observação disponível.</div>;
  let lo = Math.min(...clean, ...(baseline ? [0] : [])),
    hi = Math.max(...clean, ...(baseline ? [0] : []));
  if (hi === lo) { lo -= 0.5; hi += 0.5; }
  const spread = hi - lo,
    W = width,
    H = 222,
    left = 64,
    right = 20,
    top = 12,
    bottom = 30;
  const x = (i) =>
    left +
    (W - left - right) * (points.length === 1 ? 0.5 : i / (points.length - 1));
  const y = (v) => top + ((H - top - bottom) * (hi - v)) / spread;
  const path = values
    .map((v, i) =>
      Number.isFinite(v)
        ? `${i === 0 || !Number.isFinite(values[i - 1]) ? "M" : "L"}${x(i)},${y(v)}`
        : "",
    )
    .join(" ");
  return (
    <div className="chart" ref={chartRef}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={name}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const v = lo + spread * t;
          return (
            <g key={t}>
              <line
                x1={left}
                x2={W - right}
                y1={y(v)}
                y2={y(v)}
                stroke="var(--grid)"
                strokeDasharray="3 4"
              />
              <text
                x={left - 8}
                y={y(v) + 4}
                textAnchor="end"
                className="chart-axis"
              >
                {num(v)}
              </text>
            </g>
          );
        })}
        {baseline && (
          <line
            x1={left}
            x2={W - right}
            y1={y(0)}
            y2={y(0)}
            stroke="var(--muted)"
            opacity=".6"
          />
        )}
        <path
          d={path}
          stroke={color}
          strokeWidth="2.7"
          fill="none"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {values.map(
          (v, i) =>
            Number.isFinite(v) && (
              <circle
                key={i}
                cx={x(i)}
                cy={y(v)}
                r={points.length < 60 ? 3 : 1.5}
                fill={color}
              >
                <title>
                  {points[i][dateKey] || `#${i + 1}`} · {num(v)}
                </title>
              </circle>
            ),
        )}
        {[0, ...(width >= 380 ? [Math.floor((points.length - 1) / 2)] : []), points.length - 1]
          .filter((v, i, a) => a.indexOf(v) === i)
          .map((i) => (
            <text
              key={i}
              x={x(i)}
              y={H - 7}
              textAnchor={
                i === 0 ? "start" : i === points.length - 1 ? "end" : "middle"
              }
              className="chart-axis"
            >
              {points[i][dateKey]
                ? dateKey === "minute"
                  ? `${points[i][dateKey]}'`
                  : day(points[i][dateKey])
                : `#${i + 1}`}
            </text>
          ))}
      </svg>
    </div>
  );
}
function Bars({ rows }) {
  if (!rows?.length)
    return <div className="no-chart">Sem resultados no período.</div>;
  const max = Math.max(
    1,
    ...rows.map((r) => Math.abs(r.profit ?? r.total_profit_usdc ?? 0)),
  );
  return (
    <div className="bars">
      {rows.map((r, i) => {
        const v = r.profit ?? r.total_profit_usdc ?? 0;
        return (
          <div className="bar-row" key={i}>
            <span>{r.label ?? r.month ?? r.period ?? i + 1}</span>
            <div className="bar-track">
              <i
                className={v < 0 ? "loss" : ""}
                style={{ width: `${(100 * Math.abs(v)) / max}%` }}
              />
            </div>
            <strong className={tone(v)}>{num(v)}</strong>
          </div>
        );
      })}
    </div>
  );
}
function Metrics({ r }) {
  const s = r.summary;
  const cards = [
    ["P/L líquido", money(s.total_profit_usdc), tone(s.total_profit_usdc)],
    ["Yield", pct(s.yield_pct ?? s.roi_pct), tone(s.yield_pct ?? s.roi_pct)],
    ["Operações", num(s.total_bets, 0), ""],
    ["Win rate", pct(s.win_rate_pct), ""],
    ["Greens", num(s.greens, 0), "positive"],
    ["Reds", num(s.reds, 0), "negative"],
    ["Drawdown máx.", money(s.max_drawdown_usdc), "negative"],
    ["Odd média", num(s.avg_odd), ""],
  ];
  return (
    <>
      <div className="metrics">
        {cards.map(([label, v, c]) => (
          <div className="metric" key={label}>
            <span>{label}</span>
            <strong className={c}>{v}</strong>
          </div>
        ))}
      </div>
      <div className="metric-strip">
        <span>
          ROI banca{" "}
          <b className={tone(s.bankroll_roi_pct)}>{pct(s.bankroll_roi_pct)}</b>
        </span>
        <span>
          Volume <b>{money(s.total_stake_usdc)}</b>
        </span>
        <span>
          Taxas <b>{money(s.total_fees_usdc)}</b>
        </span>
        <span>
          Odd mín./máx.{" "}
          <b>
            {num(s.min_odd)} / {num(s.max_odd)}
          </b>
        </span>
        <span>
          Sequências <b className="positive">{s.max_winning_streak ?? "—"} G</b>{" "}
          / <b className="negative">{s.max_losing_streak ?? "—"} R</b>
        </span>
      </div>
    </>
  );
}
function BreakdownTable({ rows, onSelect, query }) {
  const sorted = [...(rows || [])]
    .filter((r) =>
      String(r.label)
        .toLowerCase()
        .includes((query || "").toLowerCase()),
    )
    .sort((a, b) => b.profit - a.profit);
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Grupo</th>
            <th>Op.</th>
            <th>P/L USDC</th>
            <th>Stake</th>
            <th>Yield</th>
            <th>Win rate</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr
              className={onSelect ? "clickable" : ""}
              tabIndex={onSelect ? 0 : undefined}
              onKeyDown={(e) => {
                if (e.key === "Enter") onSelect?.(r);
              }}
              onClick={() => onSelect?.(r)}
              key={i}
            >
              <td>{r.label}</td>
              <td>{r.operations ?? r.count}</td>
              <td className={tone(r.profit)}>{num(r.profit)}</td>
              <td>{num(r.stake)}</td>
              <td className={tone(r.yield_pct)}>{pct(r.yield_pct)}</td>
              <td>{pct(r.win_rate_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!sorted.length && (
        <div className="no-data">Nenhum grupo disponível.</div>
      )}
    </div>
  );
}
function Scenarios({ equity }) {
  const stats = useMemo(() => {
    const days = new Map();
    for (const point of equity || []) {
      const stamp = Date.parse(point.exit_at);
      if (!Number.isFinite(stamp) || !Number.isFinite(point.profit)) return null;
      const day = new Date(stamp).toISOString().slice(0, 10);
      days.set(day, (days.get(day) || 0) + point.profit);
    }
    if (days.size < 2) return null;
    const values = [...days.values()];
    let seed = 20261218;
    const profits = [], losses = [];
    for (let run = 0; run < 1000; run++) {
      let balance = 0, peak = 0, drawdown = 0;
      for (let i = 0; i < values.length; i++) {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        balance += values[Math.floor(seed / 4294967296 * values.length)];
        peak = Math.max(peak, balance);
        drawdown = Math.max(drawdown, peak - balance);
      }
      profits.push(balance);
      losses.push(drawdown);
    }
    profits.sort((a, b) => a - b);
    losses.sort((a, b) => a - b);
    return { days: days.size, profits, losses };
  }, [equity]);
  return <Panel title="Cenários de risco" right={<span className="tag">Monte Carlo · USDC</span>}>
    {!stats ? <p className="note">São necessários pelo menos dois dias de resultados válidos.</p> : <>
      <div className="coverage-grid">
        {[["P/L · 5º percentil", stats.profits[49]], ["P/L · mediana", (stats.profits[499] + stats.profits[500]) / 2],
          ["P/L · 95º percentil", stats.profits[949]], ["Drawdown diário máximo · 95º percentil", stats.losses[949]]]
          .map(([label, value]) => <div key={label}><span>{label}</span><strong>{num(value)}</strong></div>)}
      </div>
      <p className="note">Em {stats.profits.filter(p => p < 0).length} de 1.000 cenários, o saldo final ficou negativo.
        Cada cenário sorteia {stats.days} dias com reposição entre os dias com saídas em UTC. A simulação preserva o resultado
        de cada dia, ignora oscilações intradiárias e usa semente fixa 20261218. Amostras pequenas limitam a análise.
        Essa frequência não prevê a chance de perda futura.</p>
    </>}
  </Panel>;
}

function Operations({ rows, onReplay }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState("all");
  const [sort, setSort] = useState("time");
  const [reason, setReason] = useState("");
  const reasons = [...new Set((rows || []).map(o => o.exit_reason).filter(Boolean))];
  const items = useMemo(
    () =>
      [...(rows || [])]
        .filter(
          (o) =>
            (!reason || o.exit_reason === reason) &&
            `${o.game} ${o.market} ${o.score} ${o.selection}`
              .toLowerCase()
              .includes(query.toLowerCase()) &&
            (result === "all" ||
              (result === "green"
                ? o.profit > 0
                : result === "red"
                  ? o.profit < 0
                  : o.profit === 0)),
        )
        .sort((a, b) =>
          sort === "profit"
            ? b.profit - a.profit
            : sort === "loss" ? a.profit - b.profit
            : String(a.entry_at).localeCompare(String(b.entry_at)),
        ),
    [rows, query, result, sort, reason],
  );
  return (
    <>
      <div className="toolbar">
        <input
          placeholder="Buscar partida, seleção ou placar"
          aria-label="Buscar operações"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select
          aria-label="Resultado"
          value={result}
          onChange={(e) => setResult(e.target.value)}
        >
          <option value="all">Todos os resultados</option>
          <option value="green">Greens</option>
          <option value="red">Reds</option>
          <option value="void">Neutros</option>
        </select>
        <select aria-label="Motivo da saída" value={reason} onChange={e => setReason(e.target.value)}>
          <option value="">Todas as saídas</option>
          {reasons.map(key => <option key={key} value={key}>{exitLabels[key] || key}</option>)}
        </select>
        <select
          aria-label="Ordenar"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="time">Cronológico</option>
          <option value="profit">Maior lucro</option>
          <option value="loss">Maior prejuízo</option>
        </select>
        <span className="muted">{items.length} de {rows?.length ?? 0} operações · P/L {num(items.reduce((sum, op) => sum + op.profit, 0))} USDC</span>
        {(query || reason || result !== "all" || sort !== "time") && <button className="plain" onClick={() => {
          setQuery(""); setReason(""); setResult("all"); setSort("time");
        }}>Limpar filtros</button>}
      </div>
      <div className="table-wrap">
        <table className="operations">
          <thead>
            <tr>
              <th>Entrada UTC</th>
              <th>Saída UTC</th>
              <th>Partida</th>
              <th>Min. sinal → entrada</th>
              <th>Placar</th>
              <th>Seleção</th>
              <th>Odd</th>
              <th>LAY equivalente</th>
              <th>Stake</th>
              <th>Taxas</th>
              <th>P/L</th>
              <th>Motivo da saída</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {items.map((o, i) => (
              <tr key={i}>
                <td>{time(o.entry_at)}</td>
                <td>{time(o.exit_at)}</td>
                <td>{o.game}{o.clock_source === 'OpenFootball' && <small> · relógio estimado</small>}</td>
                <td>
                  {o.signal_minute ?? "—"} → {o.minute}'
                </td>
                <td>
                  <span className="score">{o.score}</span>
                </td>
                <td>{o.selection}</td>
                <td>{num(o.odd)}</td>
                <td>{num(o.lay_equivalent_odd)}</td>
                <td>{num(o.stake)}</td>
                <td>{num(o.fees)}</td>
                <td className={tone(o.profit)}>{num(o.profit)}</td>
                <td
                  className={
                    o.exit_reason === "SETTLEMENT_EXIT_NOT_EXECUTED"
                      ? "negative"
                      : ""
                  }
                >
                  {exitLabels[o.exit_reason] || o.exit_reason || "—"}
                </td>
                <td>
                  <button
                    className="small-btn"
                    onClick={() => onReplay(o.game_id, o.market)}
                  >
                    Replay ↗
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!items.length && (
          <div className="no-data">Nenhuma operação neste recorte.</div>
        )}
      </div>
    </>
  );
}

function PerformancePanel({ points }) {
  const [period, setPeriod] = useState("operations");
  const [unit, setUnit] = useState("usdc");
  const grouped = useMemo(() => groupedEquity(points, period), [points, period]);
  return <Panel title="Lucro acumulado">
    <div className="performance-controls">
      <select aria-label="Agrupar curva por" value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="operations">Por operação</option><option value="daily">Diário</option>
        <option value="weekly">Semanal</option><option value="monthly">Mensal</option>
      </select>
      <select aria-label="Unidade da curva" value={unit} onChange={e => setUnit(e.target.value)}>
        <option value="usdc">USDC</option><option value="stakes">Em stakes</option>
      </select>
    </div>
    <Curve points={grouped} valueKey={unit === "stakes" ? "cumulative_profit_stakes" : "cumulative_profit"} />
  </Panel>;
}

function Report({ r, onReplay, execute }) {
  const [tab, setTab] = useState("overview"),
    [dimension, setDimension] = useState("odd"),
    [query, setQuery] = useState(""),
    [preview, setPreview] = useState(null),
    [crossField, setCrossField] = useState("minute"),
    [crossData, setCrossData] = useState(null),
    [width, setWidth] = useState(""),
    [custom, setCustom] = useState(null);
  const dims = {
    ...DIMENSIONS,
    ...Object.fromEntries(
      Object.keys(r.breakdowns || {})
        .filter((k) => k.startsWith("indicator:"))
        .map((k) => [k, k.slice(10)]),
    ),
  };
  useEffect(() => {
    setPreview(null);
    setCrossData(null);
    setQuery("");
    setDimension("odd");
    setTab("overview");
    setWidth("");
    setCustom(null);
  }, [r.id]);
  const shown = preview?.report || preview || r;
  function changeDimension(value) {
    setDimension(value);
    setWidth("");
    setCustom(null);
  }
  const numericDimension =
    dimension === "odd" ||
    dimension === "minute" ||
    dimension.startsWith("indicator:");
  async function customBreakdown(size, filters = preview?.preview_filters) {
    if (!Number.isFinite(Number(size)) || Number(size) <= 0) return;
    const q = new URLSearchParams({ field: dimension, width: String(size) });
    if (filters && Object.keys(filters).length)
      q.set("filters", JSON.stringify(filters));
    const data = await execute(() => api(`/backtests/${r.id}/breakdown?${q}`));
    setCustom(data ? { width: Number(size), rows: data.rows } : null);
  }
  async function clearPreview() {
    setPreview(null);
    if (custom) await customBreakdown(custom.width, {});
  }
  async function filterRow(row) {
    const range = String(row.label).match(
      /^\s*([+-]?[\d.eE]+)\s*.*?<\s*([+-]?[\d.eE]+)\s*$/,
    );
    const numeric =
      dimension === "odd" ||
      dimension === "minute" ||
      dimension.startsWith("indicator:");
    const condition =
      row.filter ??
      (range
        ? { min: Number(range[1]), max: Number(range[2]) }
        : row.label === "Sem dados"
          ? null
          : numeric
            ? Number(row.label)
            : row.label);
    const previous = preview?.preview_filters || {};
    const filters = {
      ...previous,
      [dimension]: intersectFilters(previous[dimension], condition),
    };
    const data = await execute(() =>
      api(`/backtests/${r.id}/preview`, filters),
    );
    if (data) {
      setPreview({ ...data, preview_filters: filters });
      if (custom) await customBreakdown(custom.width, filters);
    }
  }
  async function crossRun() {
    const data = await execute(() =>
      api(
        `/backtests/${r.id}/cross?field1=${encodeURIComponent(dimension)}&field2=${encodeURIComponent(crossField)}`,
      ),
    );
    if (data) setCrossData(data);
  }
  return (
    <div className="report">
      <div className="report-title">
        <div>
          <span className="eyebrow">RESULTADO DO EXPERIMENTO</span>
          <h1>{r.config?.name || "Backtest"}</h1>
          <p>
            {r.source || "Polymarket"} · {MARKETS[r.config?.market]} ·{" "}
            {r.config?.side} · {r.config?.order_type}
          </p>
        </div>
        <div className="inline">
          <a
            className="secondary"
            href={`/api/backtests/${r.id}/export?format=csv`}
          >
            CSV completo
          </a>
          <a
            className="secondary"
            href={`/api/backtests/${r.id}/export?format=xlsx`}
          >
            Excel completo
          </a>
          <a
            className="secondary"
            href={`/api/backtests/${r.id}/export?format=json`}
          >
            JSON completo
          </a>
        </div>
      </div>
      <Metrics r={shown} />
      {preview && (
        <div className="preview-banner">
          Prévia sobre as operações do backtest{" "}
          <button className="plain" onClick={clearPreview}>
            Voltar ao resultado completo ×
          </button>
        </div>
      )}
      <div className="report-tabs">
        {[
          ["overview", "Visão geral"],
          ["breakdown", "Análise por faixa"],
          ["cross", "Cruzamento"],
          ["ops", "Operações"],
          ["risk", "Cenários de risco"],
          ["coverage", "Cobertura"],
        ].map(([k, l]) => (
          <button
            key={k}
            className={tab === k ? "active" : ""}
            onClick={() => setTab(k)}
          >
            {l}
          </button>
        ))}
      </div>
      {tab === "overview" && (
        <>
          <div className="graphs">
            <PerformancePanel points={shown.equity} />
            <Panel title="Drawdown" right={<span className="tag">USDC</span>}>
              <Curve
                points={shown.equity}
                valueKey="drawdown"
                color="#ff8a90"
                name="Drawdown"
              />
            </Panel>
            <Panel title="Resultado mensal">
              <Bars rows={shown.monthly} />
            </Panel>
            <Panel title="Resultado anual">
              <Bars rows={shown.yearly} />
            </Panel>
          </div>
          <div className="graphs">
            {["odd", "minute", "score", "league"].map((d) => (
              <Panel
                key={d}
                title={dims[d]}
                right={
                  <button
                    className="plain"
                    onClick={() => {
                      changeDimension(d);
                      setTab("breakdown");
                    }}
                  >
                    Analisar ↗
                  </button>
                }
              >
                <BreakdownTable rows={shown.breakdowns?.[d]} />
              </Panel>
            ))}
          </div>
        </>
      )}
      {tab === "breakdown" && (
        <Panel
          title="Onde ganha / onde perde"
          right={<span className="tag">PRÉVIA POR GRUPO</span>}
        >
          <div className="toolbar">
            <select
              aria-label="Dimensão"
              value={dimension}
              onChange={(e) => changeDimension(e.target.value)}
            >
              {Object.keys(dims).map((k) => (
                <option value={k} key={k}>
                  {dims[k]}
                </option>
              ))}
            </select>
            <input
              aria-label="Busca do grupo"
              placeholder="Buscar faixa ou grupo"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <span className="muted">Selecione uma linha para prévia.</span>
          </div>
          {numericDimension && (
            <div className="toolbar">
              <input
                type="number"
                min="0.000001"
                step="any"
                value={width}
                aria-label="Largura da faixa"
                placeholder={
                  dimension === "minute"
                    ? "Largura (minutos)"
                    : dimension === "odd"
                      ? "Largura (ex. 0,10)"
                      : "Largura do indicador"
                }
                onChange={(e) => setWidth(e.target.value)}
              />
              <button
                className="secondary"
                disabled={!(Number(width) > 0)}
                onClick={() => customBreakdown(width)}
              >
                Aplicar largura
              </button>
              {custom && (
                <button
                  className="plain"
                  onClick={() => {
                    setCustom(null);
                    setWidth("");
                  }}
                >
                  Faixas padrão ×
                </button>
              )}
            </div>
          )}
          <BreakdownTable
            rows={custom?.rows || shown.breakdowns?.[dimension]}
            query={query}
            onSelect={filterRow}
          />
          {preview && (
            <>
              <h3 className="subhead">Operações da prévia</h3>
              <Operations rows={shown.operations} onReplay={onReplay} />
            </>
          )}
        </Panel>
      )}
      {tab === "cross" && (
        <Panel title="Cruzar duas dimensões">
          <div className="toolbar">
            <select
              value={dimension}
              onChange={(e) => changeDimension(e.target.value)}
              aria-label="Primeira dimensão"
            >
              {Object.entries(dims).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <select
              value={crossField}
              onChange={(e) => setCrossField(e.target.value)}
              aria-label="Segunda dimensão"
            >
              {Object.entries(dims).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <button className="primary" onClick={crossRun} disabled={!!preview}>
              Cruzar dados
            </button>
          </div>
          {preview ? (
            <p className="note">
              Encerre a prévia para cruzar o resultado completo.
            </p>
          ) : crossData ? (
            <CrossTable data={crossData} />
          ) : (
            <Empty
              title="Análise combinada"
              text="Escolha dois campos para identificar onde o resultado se concentra."
            />
          )}
        </Panel>
      )}
      {tab === "ops" && (
        <Panel title="Detalhamento das operações">
          <Operations rows={shown.operations} onReplay={onReplay} />
        </Panel>
      )}
      {tab === "risk" && <Scenarios equity={shown.equity} />}
      {tab === "coverage" && (
        <Panel title="Cobertura e limitações">
          <div className="coverage-grid">
            {Object.entries(r.coverage || {}).map(([k, v]) => (
              <div key={k}>
                <span>{labels[k] || k}</span>
                <strong>{num(v, 0)}</strong>
              </div>
            ))}
          </div>
          <ul className="limits">
            {(r.limitations || []).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          <details>
            <summary>Configuração completa</summary>
            <pre>{JSON.stringify(r.config, null, 2)}</pre>
          </details>
        </Panel>
      )}
    </div>
  );
}
function CrossTable({ data }) {
  const cells = data.cells || data.rows || [];
  if (!Array.isArray(cells) || !cells.length)
    return (
      <Empty
        title="Sem cruzamentos"
        text="Nenhum grupo formado para esses campos."
      />
    );
  const rows = cells.flatMap((r) =>
    Array.isArray(r.cells)
      ? r.cells.map((c) => ({ ...c, first: r.label ?? r.row ?? r.key }))
      : r,
  );
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>1ª dimensão</th>
            <th>2ª dimensão</th>
            <th>Operações</th>
            <th>P/L USDC</th>
            <th>Yield</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.field1 ?? r.first ?? r.row ?? r.label1 ?? r.x ?? "—"}</td>
              <td>
                {r.field2 ?? r.second ?? r.column ?? r.label2 ?? r.y ?? "—"}
              </td>
              <td>{r.operations ?? r.count ?? r.total_bets}</td>
              <td className={tone(r.profit ?? r.total_profit_usdc)}>
                {num(r.profit ?? r.total_profit_usdc)}
              </td>
              <td>{pct(r.yield_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PageHeader({ title, text }) {
  return <div className="simple-heading"><div><h1>{title}</h1><p>{text}</p></div></div>;
}

function Replay({ game, market, setGame, setMarket, execute }) {
  const [priceDistance, setPriceDistance] = useState(0.1);
  const [scoreMode, setScoreMode] = useState("exact");
  const [games, setGames] = useState([]),
    [data, setData] = useState(null),
    [index, setIndex] = useState(0),
    [playing, setPlaying] = useState(false),
    [similar, setSimilar] = useState(null);
  useEffect(() => {
    execute(() => api("/games")).then((a) => {
      if (a) setGames(a);
    });
  }, []);
  async function load(id, m) {
    setSimilar(null);
    if (!id) {
      setData(null);
      return;
    }
    const result = await execute(() =>
      api(`/replay/${encodeURIComponent(id)}?market=${encodeURIComponent(m)}`),
    );
    if (result) {
      setData(result);
      setIndex(0);
      setPlaying(false);
    }
  }
  useEffect(() => {
    load(game, market);
  }, [game, market]);
  const snapshots = data?.snapshots || [];
  const s = snapshots[index];
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(
      () =>
        setIndex((i) => {
          if (i >= snapshots.length - 1) {
            setPlaying(false);
            return i;
          }
          return i + 1;
        }),
      450,
    );
    return () => clearInterval(timer);
  }, [playing, snapshots.length]);
  const available = (data?.prices || []).filter(
    (p) => s && new Date(p.ts).getTime() + 60000 <= new Date(s.ts).getTime(),
  );
  return (
    <>
      <PageHeader
        title="Replay de partida"
        text="Reconstrua o estado do jogo e os preços conhecidos a cada instante."
      />
      <Panel title="Selecionar partida">
        <div className="toolbar">
          <select
            aria-label="Partida"
            value={game || ""}
            onChange={(e) => setGame(e.target.value)}
          >
            <option value="">Selecione a partida</option>
            {games.map((g) => (
              <option key={g.game_id} value={g.game_id}>
                {day(g.start)} · {g.title}
              </option>
            ))}
          </select>
          <select
            aria-label="Mercado do replay"
            value={market}
            onChange={(e) => setMarket(e.target.value)}
          >
            {Object.entries(MARKETS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
      </Panel>
      {data ? (
        <>
          <div className="scoreboard">
            <span>
              {s?.period || "—"} · {s?.minute ?? "—"}'
            </span>
            <h1>{data.game}</h1>
            <div className="huge-score">
              {s?.score_h ?? "—"} <span>:</span> {s?.score_a ?? "—"}
            </div>
            <small>{time(s?.ts)} UTC</small>
          </div>
          <Panel title="Linha temporal">
            <div className="replay-controls">
              <button
                className="secondary"
                onClick={() => setIndex((i) => Math.max(0, i - 1))}
              >
                ◀
              </button>
              <button className="primary" onClick={() => setPlaying((v) => !v)}>
                {playing ? "Pausar" : "▶ Reproduzir"}
              </button>
              <button
                className="secondary"
                onClick={() =>
                  setIndex((i) => Math.min(snapshots.length - 1, i + 1))
                }
              >
                ▶
              </button>
              <input
                aria-label="Posição do replay"
                type="range"
                min="0"
                max={Math.max(0, snapshots.length - 1)}
                value={index}
                onChange={(e) => setIndex(Number(e.target.value))}
              />
              <span>
                {index + 1}/{snapshots.length}
              </span>
            </div>
            <Curve
              points={available}
              valueKey="close"
              dateKey="ts"
              name="Preço observado"
              baseline={false}
            />
            <p className="note">
              Apenas candles encerrados antes do instante escolhido são
              exibidos.
            </p>
          </Panel>
          <Panel title="Estados observados">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>UTC</th>
                    <th>Período</th>
                    <th>Minuto</th>
                    <th>Placar</th>
                  </tr>
                </thead>
                <tbody>
                  {snapshots
                    .slice(0, index + 1)
                    .slice(-12)
                    .reverse()
                    .map((s, i) => (
                      <tr key={i}>
                        <td>{time(s.ts)}</td>
                        <td>{s.period}</td>
                        <td>{s.minute}</td>
                        <td>
                          {s.score_h}-{s.score_a}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Panel>
          <Panel
            title="Jogos parecidos"
            right={
              <button
                className="secondary"
                disabled={!s?.minute}
                onClick={async () => {
                  const a = await execute(() =>
                    api(
                      `/replay/${encodeURIComponent(game)}/similar?${new URLSearchParams({ minute: s.minute, market, max_price_diff: priceDistance, score_mode: scoreMode })}`,
                    ),
                  );
                  if (a) setSimilar(a);
                }}
              >
                Buscar no minuto {s?.minute ?? "—"}
              </button>
            }
          >
            <div className="toolbar">
              <Field label="Diferença máxima de preço">
                <input type="number" min="0" max="1" step="0.01" value={priceDistance}
                  onChange={(e) => setPriceDistance(Number(e.target.value))} />
              </Field>
              <Field label="Critério de placar">
                <select value={scoreMode} onChange={(e) => setScoreMode(e.target.value)}>
                  <option value="exact">Placar exato</option>
                  <option value="total">Total de gols</option>
                  <option value="any">Qualquer placar</option>
                </select>
              </Field>
            </div>
            {similar ? (
              <>
                <p className="note">
                  {similar.reason ||
                    "Comparação retrospectiva por minuto, placar e preço."}
                </p>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Jogo</th>
                        <th>Min.</th>
                        <th>Placar</th>
                        <th>Preço</th>
                        <th>Resultado</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {(similar.matches || []).map((m, i) => (
                        <tr key={i}>
                          <td>{m.game}</td>
                          <td>{m.minute}</td>
                          <td>{m.score}</td>
                          <td>{num(m.price)}</td>
                          <td>{m.outcome}</td>
                          <td>
                            <button
                              className="small-btn"
                              onClick={() => setGame(m.game_id)}
                            >
                              Replay ↗
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <p className="note">
                Selecione um minuto para comparar situações históricas
                semelhantes.
              </p>
            )}
          </Panel>
        </>
      ) : (
        <Empty
          title="Selecione um jogo"
          text="Explore os eventos reais do catálogo."
        />
      )}
    </>
  );
}
function App() {
  const [universe, setUniverse] = useState('polymarket');
  const [page, setPage] = useState("backtest"),
    [config, setConfig] = useState({ ...DEFAULT }),
    [catalog, setCatalog] = useState(null),
    [capabilities, setCapabilities] = useState(null),
    [runs, setRuns] = useState([]),
    [report, setReport] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [game, setGame] = useState(""),
    [replayMarket, setReplayMarket] = useState(DEFAULT.market),
    [light, setLight] = useState(false);
  async function execute(fn) {
    setBusy(true);
    setError("");
    try {
      return await fn();
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  }
  async function refresh() {
    const values = await Promise.allSettled([
      api("/catalog"),
      api("/backtests"),
      api("/form-capabilities"),
    ]);
    if (values[0].status === "fulfilled") setCatalog(values[0].value);
    else setError(values[0].reason.message);
    if (values[1].status === "fulfilled") setRuns(values[1].value);
    if (values[2].status === "fulfilled") setCapabilities(values[2].value);
    return values[1].status === "fulfilled" ? values[1].value : [];
  }
  useEffect(() => {
    refresh();
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
  }, [light]);
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [page]);
  useEffect(() => {
    if (report?.id && page === "backtest") {
      if (window.innerWidth <= 850)
        document
          .querySelector(".results-space")
          ?.scrollIntoView({ block: "start" });
      else window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, [report?.id]);
  async function run() {
    const result = await execute(() => api("/backtests", config));
    if (result) {
      setReport(result);
      setNotice("Backtest concluído.");
      setPage("reports");
      await refresh();
    }
  }
  async function open(id) {
    const result = await execute(() => api(`/backtests/${id}`));
    if (result) {
      setReport(result);
      setPage("reports");
    }
  }
  function replay(id, market) {
    setGame(id);
    setReplayMarket(market);
    setPage("replay");
  }
  const nav = [
    ["backtest", "▦", "Novo backtest"],
    ["reports", "▥", "Relatórios"],
  ];
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">PF</div>
          <div>
            <b>PolyFootball</b>
            <small>BACKTEST STUDIO</small>
          </div>
        </div>
        <div className="nav-label">BACKTEST</div>
        <nav>
          {nav.map(([id, icon, label]) => (
            <button
              className={page === id ? "active" : ""}
              onClick={() => {
                setPage(id);
                if (id === "reports") setReport(null);
                setError("");
                setNotice("");
              }}
              key={id}
            >
              <span className="nav-icon">{icon}</span>
              {label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="status">
            <i /> Ambiente local
          </div>
          <span className="muted">Simulação histórica</span>
          <button className="theme-btn" onClick={() => setLight((v) => !v)}>
            {light ? "☾ Tema escuro" : "☼ Tema claro"}
          </button>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <div>
            <span className="muted">POLYFOOTBALL /</span>{" "}
            <strong>{nav.find(([id]) => id === page)?.[2]}</strong>
          </div>
          <div className="top-status">
            <span className="tag">PESQUISA OFFLINE</span>
            <span className="muted">
              {catalog
                ? `Polymarket: ${catalog.games} jogos · Pré-jogo: ${catalog.pregame?.games ?? 0}`
                : "Carregando catálogo…"}
            </span>
          </div>
        </header>
        {(error || notice) && (
          <div
            className={`alert ${error ? "error" : ""}`}
            role={error ? "alert" : "status"}
          >
            {error || notice}
            <button
              className="plain"
              onClick={() => {
                setError("");
                setNotice("");
              }}
            >
              ×
            </button>
          </div>
        )}
        {busy && (
          <div className="loading" role="status">
            Processando consulta…
          </div>
        )}
        {page === "backtest" && (
          <div className="simple-workspace">
            <div className="toolbar" aria-label="Base de dados">
              <button className={universe === 'polymarket' ? 'primary' : 'secondary'}
                aria-pressed={universe === 'polymarket'}
                onClick={() => setUniverse('polymarket')}>Polymarket em jogo · {num(catalog?.games, 0)} jogos</button>
              <button className={universe === 'pregame' ? 'primary' : 'secondary'}
                aria-pressed={universe === 'pregame'}
                onClick={() => setUniverse('pregame')}>Pré-jogo · Football-Data · {num(catalog?.pregame?.games, 0)} jogos</button>
            </div>
            {catalog && universe === 'polymarket' && <p className="note">
              {catalog.period?.map(day => day.split("-").reverse().join("/")).join(" a ")} · {num(catalog.contracts, 0)} contratos · {num(catalog.candles, 0)} barras de preço.
              {" "}{num(catalog.trade_bars || 0, 0)} barras adicionais de negócios públicos.
              {catalog.modeled_games > 0 && <label style={{display:"block"}}>
                <input type="checkbox" checked={!!config.observed_clock_only}
                  onChange={e => setConfig({...config, observed_clock_only:e.target.checked})} />
                {" "}Usar só os {catalog.games - catalog.modeled_games} jogos com relógio observado.
                {" "}Nos outros {catalog.modeled_games}, o horário dos gols é estimado por minuto (OpenFootball).
              </label>}
              {" "}Entradas e saídas simuladas, sem confirmação de liquidez histórica.
            </p>}
            {universe === 'pregame' ? <PregamePanel api={api} inventory={catalog?.pregame} /> :
            <BacktestForm config={config} setConfig={setConfig} catalog={catalog} capabilities={capabilities}
              markets={marketOptions(catalog)} run={run} busy={busy}
              reset={() => { setConfig({ ...DEFAULT }); setError(""); setNotice(""); }} />}
          </div>
        )}
        {page === "reports" && (
          <div className="page">
            {report && <div className="toolbar">
                <button className="secondary" onClick={() => { setReport(null); setNotice(""); }}>Todos os relatórios</button>
                <button
                  className="secondary"
                  onClick={() => {
                    setConfig({ ...DEFAULT, ...report.config });
                    setUniverse("polymarket");
                    setPage("backtest");
                  }}
                >
                  Editar configuração
                </button>
            </div>}
            {report ? (
              <Report
                key={report.id}
                r={report}
                onReplay={replay}
                execute={execute}
              />
            ) : (
              <ReportCards runs={runs} open={open} busy={busy} create={() => setPage("backtest")} />
            )}
          </div>
        )}
        {page === "replay" && (
          <div className="page">
            <button className="secondary" onClick={() => setPage("reports")}>Voltar ao relatório</button>
            <Replay
              game={game}
              market={replayMarket}
              setGame={setGame}
              setMarket={setReplayMarket}
              execute={execute}
            />
          </div>
        )}
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
