import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import PortfolioRisk from "./PortfolioRisk";
import ExpectationPanel from "./ExpectationPanel";
import OperationRegistry from "./OperationRegistry";
import { RobotCheck, SourceRegistryPanel } from "./SourceAndRobotPanels";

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
const statLabels = {
  liquidity: "Volume negociado (contratos/barra)",
  volume_contracts: "Volume negociado (contratos/barra)",
  odd_decimal: "Odd decimal",
  minute: "Minuto",
  score_total: "Total de gols",
  score_h: "Gols mandante",
  score_a: "Gols visitante",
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
function download(name, value) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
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
function StrategyForm({ config, setConfig, catalog, run, save, busy }) {
  const [coverage, setCoverage] = useState(null);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      api("/strategy-coverage", config)
        .then((value) => { if (active) setCoverage(value); })
        .catch(() => { if (active) setCoverage(null); });
    }, 500);
    setCoverage(null);
    return () => { active = false; clearTimeout(timer); };
  }, [config]);
  const [presets, setPresets] = useState([]);
  const [presetNote, setPresetNote] = useState("");
  const [groupText, setGroupText] = useState(
    JSON.stringify(config.rule_groups || [], null, 2),
  );
  const [groupError, setGroupError] = useState("");
  useEffect(() => {
    api("/presets")
      .then(setPresets)
      .catch(() => {});
  }, []);
  useEffect(() => {
    setGroupText(JSON.stringify(config.rule_groups || [], null, 2));
    setGroupError("");
  }, [config.rule_groups]);
  const resetGroups = (groups) => {
    setGroupText(JSON.stringify(groups || [], null, 2));
    setGroupError("");
  };
  const set = (k, v) => setConfig((c) => ({ ...c, [k]: v }));
  const field = (k, label, opts = {}) => (
    <Field label={label} full={opts.full}>
      <input
        type={opts.type || "text"}
        value={config[k] ?? ""}
        min={opts.min}
        max={opts.max}
        step={opts.step}
        placeholder={opts.placeholder}
        onChange={(e) =>
          set(
            k,
            opts.type === "number"
              ? e.target.value === ""
                ? null
                : Number(e.target.value)
              : e.target.value,
          )
        }
        required={opts.required}
      />
    </Field>
  );
  const select = (k, label, options, full = false) => (
    <Field label={label} full={full}>
      <select value={config[k]} onChange={(e) => set(k, e.target.value)}>
        {Object.entries(options).map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </Field>
  );
  const indicatorRows = Object.entries(config.indicators || {});
  const fields = [
    ...new Set([
      ...(catalog?.available_stats || ["minute", "score_total", "odd_decimal"]),
      ...indicatorRows.map(([key]) => key),
    ]),
  ];
  function rule(i, patch) {
    set(
      "rules",
      config.rules.map((r, j) => (i === j ? { ...r, ...patch } : r)),
    );
  }
  function renameIndicator(old, fresh, expr) {
    if (fresh !== old && Object.hasOwn(config.indicators, fresh)) return;
    setConfig((c) => ({
      ...c,
      indicators: Object.fromEntries(
        Object.entries(c.indicators).map(([k, v]) =>
          k === old ? [fresh, expr] : [k, v],
        ),
      ),
      rules: c.rules.map((r) => (r.field === old ? { ...r, field: fresh } : r)),
    }));
  }
  return (
    <form
      className="builder"
      onSubmit={(e) => {
        e.preventDefault();
        run();
      }}
    >
      <div className="builder-title">
        <div>
          <span className="eyebrow">CONFIGURAÇÃO</span>
          <h2>Nova estratégia</h2>
        </div>
        <button
          type="button"
          className="plain"
          onClick={() => {
            setConfig({ ...DEFAULT });
            resetGroups(DEFAULT.rule_groups);
            setPresetNote("");
          }}
        >
          Limpar
        </button>
      </div>
      <RobotCheck config={config} api={api} />
      {presets.length > 0 && (
        <>
          <Field label="Carregar estratégia de referência" full>
            <select
              defaultValue=""
              onChange={(e) => {
                const p = presets.find((p) => p.id === e.target.value);
                if (p) {
                  setConfig({ ...DEFAULT, ...p.config });
                  resetGroups(p.config.rule_groups || DEFAULT.rule_groups);
                  const status = {
                    pilot: "Controle piloto",
                    control_without_indicator: "Controle sem indicador original",
                    missing_live_statistics: "Estatísticas temporais incompletas",
                  }[p.status] || p.status;
                  setPresetNote(`${status}${p.note ? " · " + p.note : ""}`);
                }
                e.target.value = "";
              }}
            >
              <option value="">Selecionar preset…</option>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.config.name}
                </option>
              ))}
            </select>
          </Field>
          {presetNote && <p className="note">{presetNote}</p>}
          <Field label="Fonte de estatísticas">
            <select value={config.statistics_provider || ""} onChange={(e) => set("statistics_provider", e.target.value || null)}>
              <option value="">Sem fonte adicional</option>
              {(catalog?.statistics_providers || []).map((provider) => <option key={provider} value={provider}>{provider}</option>)}
            </select>
          </Field>
          {coverage && Object.entries(coverage.expressions).some(([, item]) => item.missing_fields.length > 0) && (
            <p className="note" role="status">
              Campos ausentes no adaptador atual · {Object.entries(coverage.expressions)
                .filter(([, item]) => item.missing_fields.length > 0)
                .map(([name, item]) => `${name}: ${item.missing_fields.join(", ")}`).join(" · ")}
            </p>
          )}
          {coverage && Object.entries(coverage.expressions).some(([, item]) =>
            Object.keys(item.games_with_field || {}).length > 0 || item.history_minutes?.length > 0) && (
            <div className="note" role="status">
              <p>Cobertura em {coverage.eligible_games} partidas elegíveis. A disponibilidade por minuto exige verificação.</p>
              {Object.entries(coverage.expressions).map(([name, item]) => (
                <p key={name}>{name} · {Object.entries(item.games_with_field || {})
                  .map(([field, count]) => `${field}: ${count}/${coverage.eligible_games}`).join(" · ")}
                  {item.status === "history_required" ? " · Exige histórico de valores" : ""}
                </p>
              ))}
            </div>
          )}
        </>
      )}
      <div className="form-section">
        <h3>Mercado & entrada</h3>
        <div className="form-grid">
          {field("name", "Nome da estratégia", { full: true, required: true })}
          {select("market", "Mercado", marketOptions(catalog), true)}
          {select("side", "Lado", {
            BACK: "BACK · seleção",
            LAY: "LAY · oposto",
          })}
          {field("score", "Placar (ou lista)", { placeholder: "0-0,1-1" })}
          {field("min_minute", "Minuto inicial", {
            type: "number",
            min: 1,
            max: 90,
          })}
          {field("max_minute", "Minuto final", {
            type: "number",
            min: 1,
            max: 90,
          })}
          {field("min_odd", "Odd mínima", {
            type: "number",
            min: 1.01,
            step: 0.01,
          })}
          {field("max_odd", "Odd máxima", {
            type: "number",
            min: 1.01,
            step: 0.01,
          })}
          {field("start_date", "De (UTC)", { type: "date" })}
          {field("end_date", "Até (UTC)", { type: "date" })}
          {field("limit_games", "Limite de partidas", {
            type: "number",
            min: 1,
            placeholder: "Todas",
            full: true,
          })}
          {["teams", "exclude_teams"].map((k) => (
            <Field
              key={k}
              label={k === "teams" ? "Incluir times" : "Excluir times"}
              full
            >
              <select
                multiple
                size="3"
                value={config[k] || []}
                onChange={(e) =>
                  set(
                    k,
                    [...e.target.selectedOptions].map((o) => o.value),
                  )
                }
              >
                {(catalog?.teams || []).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </Field>
          ))}
          {["include_leagues", "exclude_leagues"].map((k) => (
            <Field
              key={k}
              label={
                k === "include_leagues"
                  ? "Incluir competições"
                  : "Excluir competições"
              }
              full
            >
              <select
                multiple
                size="2"
                value={config[k] || []}
                onChange={(e) =>
                  set(
                    k,
                    [...e.target.selectedOptions].map((o) => o.value),
                  )
                }
              >
                {(catalog?.leagues || ["Copa do Mundo 2026"]).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </Field>
          ))}
        </div>
        {config.side === "LAY" && (
          <p className="note">
            Odds de entrada: seleção original. Stake: responsabilidade na
            seleção oposta.
          </p>
        )}
      </div>
      <details className="form-section" open>
        <summary>Gestão de banca & execução</summary>
        <div className="form-grid">
          {field("initial_bank", "Banca inicial (USDC)", {
            type: "number",
            min: 0.01,
            step: 0.01,
          })}
          {field("stake", "Stake", { type: "number", min: 0.01, step: 0.01 })}
          {select("stake_mode", "Gestão", {
            FIXED_USDC: "Valor fixo",
            PCT_BANK: "% da banca",
          })}
          {select("order_type", "Tipo de ordem", {
            TAKER: "Taker",
            MAKER: "Maker",
          })}
          {field("spread_pct", "Spread simulado (%)", {
            type: "number",
            min: 0,
            max: 50,
            step: 0.1,
          })}
          {field("latency_seconds", "Latência (s)", {
            type: "number",
            min: 0,
            max: 120,
          })}
          {field("ttl_min", "TTL (min)", { type: "number", min: 1, max: 15 })}
          {field("max_price_age_min", "Validade preço (min)", {
            type: "number",
            min: 1,
            max: 15,
          })}
          {field("max_state_age_min", "Validade do estado (min)", {
            type: "number",
            min: 1,
            max: 15,
          })}
          {field("fee_rate", "Taxa (coeficiente)", {
            type: "number",
            min: 0,
            max: 1,
            step: 0.001,
          })}
          {field("builder_fee_pct", "Builder fee (%)", {
            type: "number",
            min: 0,
            step: 0.1,
          })}
          {field("maker_adverse_pct", "Maker adverso (%)", {
            type: "number",
            min: 0,
            max: 100,
            step: 1,
          })}
          {select("min_policy", "Mínimo de ordem", {
            REJECT: "Rejeitar",
            ADJUST: "Ajustar",
          })}
          {field("stop_red_daily", "Stop diário (USDC)", {
            type: "number",
            min: 0.01,
            step: 0.01,
            placeholder: "Desativado",
            full: true,
          })}
        </div>
        <div className="note">
          Execução hipotética sobre negócios agregados. O filtro de volume
          considera contratos negociados na barra.
        </div>
      </details>
      <details className="form-section">
        <summary>Regras de saída</summary>
        <div className="form-grid">
          {select(
            "exit_mode",
            "Saída",
            {
              SETTLEMENT: "Liquidação",
              MINUTE: "Por minuto",
              GOAL: "Após gol",
              STOP: "Stop gain/loss",
            },
            true,
          )}
          {config.exit_mode === "MINUTE" &&
            field("exit_minute", "Minuto de saída", {
              type: "number",
              min: 1,
              max: 90,
              full: true,
            })}
          {config.exit_mode === "STOP" && (
            <>
              {field("stop_loss_pct", "Stop loss (%)", {
                type: "number",
                min: 0,
                max: 100,
              })}
              {field("take_profit_pct", "Take profit (%)", {
                type: "number",
                min: 0,
              })}
            </>
          )}
        </div>
      </details>
      <details className="form-section">
        <summary>Indicadores & condições</summary>
        <p className="note">
          Fórmulas aritméticas e delta(campo, minutos). Dados ausentes reprovam
          condições.
        </p>
        {indicatorRows.map(([name, expr]) => (
          <div className="indicator" key={name}>
            <input
              aria-label="Nome do indicador"
              defaultValue={name}
              onBlur={(e) => renameIndicator(name, e.target.value, expr)}
            />
            <div className="inline">
              <input
                aria-label="Fórmula"
                value={expr}
                onChange={(e) =>
                  set("indicators", {
                    ...config.indicators,
                    [name]: e.target.value,
                  })
                }
              />
              <button
                type="button"
                className="plain"
                title="Remover indicador"
                onClick={() =>
                  set(
                    "indicators",
                    Object.fromEntries(
                      indicatorRows.filter(([k]) => k !== name),
                    ),
                  )
                }
              >
                ×
              </button>
            </div>
          </div>
        ))}
        <button
          type="button"
          className="small-btn"
          onClick={() => {
            let n = 1;
            while (Object.hasOwn(config.indicators, `ind_${n}`)) n++;
            set("indicators", {
              ...config.indicators,
              [`ind_${n}`]: "score_total",
            });
          }}
        >
          + Indicador
        </button>
        {config.rules.map((r, i) => (
          <div className="rule" key={i}>
            <select
              aria-label="Campo da condição"
              value={r.field}
              onChange={(e) => rule(i, { field: e.target.value })}
            >
              {[...new Set([...fields, r.field])].map((f) => (
                <option key={f} value={f}>
                  {statLabels[f] || f}
                </option>
              ))}
            </select>
            <select
              aria-label="Operador"
              value={r.op}
              onChange={(e) =>
                rule(i, {
                  op: e.target.value,
                  value: e.target.value === "between" ? [0, 1] : 0,
                })
              }
            >
              {["==", "!=", ">", ">=", "<", "<=", "between"].map((o) => (
                <option key={o}>{o}</option>
              ))}
            </select>
            <input
              aria-label="Valor da condição"
              type={r.op === "between" ? "text" : "number"}
              step="any"
              value={Array.isArray(r.value) ? r.value.join(",") : r.value}
              onChange={(e) =>
                rule(i, {
                  value:
                    r.op === "between"
                      ? e.target.value.split(",").map(Number)
                      : Number(e.target.value),
                })
              }
            />
            <button
              type="button"
              className="plain"
              onClick={() =>
                set(
                  "rules",
                  config.rules.filter((_, j) => j !== i),
                )
              }
            >
              ×
            </button>
          </div>
        ))}
        <button
          type="button"
          className="small-btn"
          onClick={() =>
            set("rules", [
              ...config.rules,
              { field: fields[0], op: ">=", value: 0 },
            ])
          }
        >
          + Condição
        </button>
        <p className="note">Todas as condições são combinadas por E (AND).</p>
      </details>
      <details className="form-section">
        <summary>Grupos de condições (JSON)</summary>
        <p className="note">
          Grupos combinados por OU (OR); condições no grupo combinadas por E
          (AND).
        </p>
        <textarea
          aria-label="Grupos de condições JSON"
          value={groupText}
          onChange={(e) => {
            setGroupText(e.target.value);
            try {
              const v = JSON.parse(e.target.value);
              if (!Array.isArray(v)) throw Error("Use um array de grupos.");
              setGroupError("");
            } catch (err) {
              setGroupError(err.message);
            }
          }}
          onBlur={() => {
            if (!groupError) set("rule_groups", JSON.parse(groupText));
          }}
        />
        {groupError && <p className="negative">{groupError}</p>}
      </details>
      <div className="builder-actions">
        <button
          type="submit"
          className="primary"
          disabled={busy || !!groupError}
        >
          {busy ? "Executando…" : "▶ Executar backtest"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy || !!groupError}
          onClick={save}
        >
          Salvar estratégia
        </button>
      </div>
    </form>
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
function Operations({ rows, onReplay }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState("all");
  const [sort, setSort] = useState("time");
  const items = useMemo(
    () =>
      [...(rows || [])]
        .filter(
          (o) =>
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
            : String(a.entry_at).localeCompare(String(b.entry_at)),
        ),
    [rows, query, result, sort],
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
        <select
          aria-label="Ordenar"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="time">Cronológico</option>
          <option value="profit">Maior lucro</option>
        </select>
        <span className="muted">{items.length} operações</span>
      </div>
      <div className="table-wrap">
        <table className="operations">
          <thead>
            <tr>
              <th>Entrada UTC</th>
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
                <td>{o.game}</td>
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
            <Panel
              title="Lucro acumulado"
              right={<span className="tag">USDC</span>}
            >
              <Curve points={shown.equity} />
            </Panel>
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
function PageHeader({ title, text, action }) {
  return (
    <div className="page-title">
      <div>
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
      {action}
    </div>
  );
}
function Optimize({ config, execute }) {
  const [walk, setWalk] = useState(null);
  const [minTrain, setMinTrain] = useState(5);
  const [field, setField] = useState("min_minute"),
    [values, setValues] = useState("10, 15, 20, 25"),
    [result, setResult] = useState(null);
  const parsedValues = values.split(",").map((v) => v.trim() === "" ? NaN : Number(v.trim()));
  const validValues = parsedValues.length >= 2 && parsedValues.length <= 30 &&
    parsedValues.every(Number.isFinite) && new Set(parsedValues).size === parsedValues.length;
  async function run() {
    const result = await execute(() =>
      api("/optimize", {
        config,
        field,
        values: parsedValues,
      }),
    );
    if (result) setResult(result);
  }
  return (
    <>
      <Panel title="Validação walk-forward">
          <button className="secondary" onClick={async () => {
          const result = await execute(() => api("/walk-forward", { config, folds: 3 }));
          if (result) setWalk(result);
        }}>Validar configuração em três janelas</button>
        <div className="toolbar">
          <label>Mínimo de operações no treino{" "}
            <input type="number" min="1" step="1" value={minTrain}
              onChange={(e) => setMinTrain(Number(e.target.value))} />
          </label>
          <button className="secondary" disabled={!validValues || !Number.isInteger(minTrain) || minTrain < 1}
            onClick={async () => {
              const result = await execute(() => api("/walk-forward", {
                config, folds: 3, field, min_train_operations: minTrain,
                values: parsedValues,
              }));
              if (result) setWalk(result);
            }}>Selecionar variante no treino</button>
        </div>
        {walk && <>
          <p className="note">{walk.warning}</p>
          <div className="table-wrap"><table>
            <thead><tr><th>Início teste</th><th>Fim teste</th><th>Valor selecionado</th><th>Operações</th><th>Yield teste</th></tr></thead>
            <tbody>{walk.windows.map((w) => <tr key={w.test_start}>
              <td>{w.test_start}</td><td>{w.test_end}</td><td>{w.selected_value ?? "—"}</td>
              <td>{w.test?.total_bets ?? "—"}</td><td>{w.test ? pct(w.test.yield_pct) : "Sem amostra"}</td>
            </tr>)}</tbody>
          </table></div>
          {walk.out_of_sample && <p className="note">
            Fora da amostra · {walk.out_of_sample.total_bets} operações · Yield{" "}
            {walk.out_of_sample.yield_pct == null ? "—" : pct(walk.out_of_sample.yield_pct)}
            {" "}· {walk.out_of_sample.skipped_windows} janelas sem seleção
          </p>}
          {walk.mode === "selection" && walk.windows.map((w) => w.selection_diagnostic && (
            <div className="note" key={w.test_start}>
              <p>Treino até {w.train_end} · Diagnóstico de {w.selection_diagnostic.variants} variantes</p>
              <p>Fração de cauda {pct(100 * w.selection_diagnostic.tail_fraction)} ·
                {w.selection_diagnostic.days} dias · Blocos de {w.selection_diagnostic.block_days} dias</p>
              <p>{w.selection_diagnostic.warning}</p>
            </div>
          ))}
        </>}
      </Panel>
      <PageHeader
        title="Otimização"
        text="Varie um parâmetro e compare treino e teste temporal."
      />
      <Panel title={config.name}>
        <div className="toolbar">
          <select
            aria-label="Parâmetro"
            value={field}
            onChange={(e) => setField(e.target.value)}
          >
            {Object.entries({
              min_minute: "Minuto inicial",
              max_minute: "Minuto final",
              min_odd: "Odd mínima",
              max_odd: "Odd máxima",
              ttl_min: "TTL",
              spread_pct: "Spread",
              stake: "Stake",
            }).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <input
            aria-label="Valores testados"
            value={values}
            onChange={(e) => setValues(e.target.value)}
          />
          <button className="primary" onClick={run} disabled={!validValues}>
            Executar varredura
          </button>
        </div>
        <p className="note">
          Informe de 2 a 30 valores distintos separados por vírgula. A estratégia
          configurada no editor é a base.
        </p>
      </Panel>
      {result && (
        <Panel title={`Divisão temporal · ${result.split_date}`}>
          <p className="warning">{result.warning}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Valor</th>
                  <th>Treino op.</th>
                  <th>Treino P/L</th>
                  <th>Treino Yield</th>
                  <th>Teste op.</th>
                  <th>Teste P/L</th>
                  <th>Teste Yield</th>
                </tr>
              </thead>
              <tbody>
                {result.results.map((row, i) => (
                  <tr key={i}>
                    <td>{row.value}</td>
                    {row.error ? (
                      <td colSpan="6">{row.error}</td>
                    ) : (
                      <>
                        <td>{row.train.total_bets}</td>
                        <td className={tone(row.train.total_profit_usdc)}>
                          {num(row.train.total_profit_usdc)}
                        </td>
                        <td>{pct(row.train.yield_pct)}</td>
                        <td>{row.test.total_bets}</td>
                        <td className={tone(row.test.total_profit_usdc)}>
                          {num(row.test.total_profit_usdc)}
                        </td>
                        <td>{pct(row.test.yield_pct)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  );
}
function Auditor({ r, execute }) {
  const [audit, setAudit] = useState(null);
  useEffect(() => setAudit(null), [r?.id]);
  return (
    <>
      <PageHeader
        title="Auditoria"
        text="Reúna as evidências, premissas e sensibilidade da estratégia."
      />
      <ExpectationPanel execute={execute} api={api} />
      {!r ? (
        <Empty
          title="Nenhum backtest selecionado"
          text="Execute ou abra um resultado para gerar a auditoria."
        />
      ) : (
        <Panel
          title={r.config?.name}
          right={
            <button
              className="primary"
              onClick={async () => {
                const a = await execute(() =>
                  api(`/backtests/${r.id}/audit-payload`, {}),
                );
                if (a) setAudit(a);
              }}
            >
              Gerar auditoria
            </button>
          }
        >
          {audit ? (
            <>
              <div className="toolbar">
                <button
                  className="secondary"
                  onClick={() => download("auditoria.json", audit)}
                >
                  Exportar JSON
                </button>
                <button
                  className="secondary"
                  onClick={() =>
                    navigator.clipboard.writeText(
                      JSON.stringify(audit, null, 2),
                    )
                  }
                >
                  Copiar para IA
                </button>
              </div>
              {audit.stability && (
                <div>
                  <h3>Estabilidade temporal</h3>
                  <p className="note">
                    Janela recente de {audit.stability.window} operações.
                    Amostra mínima de referência {audit.stability.minimum}.
                  </p>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Período</th><th>Operações</th><th>Resultado</th><th>Yield</th><th>Drawdown</th></tr></thead>
                      <tbody>
                        {[
                          ...audit.stability.blocks.map((block, i) => ({ ...block, label: `Bloco ${i + 1}` })),
                          { ...audit.stability.recent, label: "Recente" },
                        ].map((block) => (
                          <tr key={block.label}>
                            <td>{block.label}</td><td>{block.count}</td>
                            <td>{num(block.profit)}</td>
                            <td>{block.yield_pct == null ? "—" : pct(block.yield_pct)}</td>
                            <td>{num(block.max_drawdown)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {audit.stability.alerts.map((alert) => <p className="note" key={alert}>{alert}</p>)}
                </div>
              )}
              <details><summary>Dados da auditoria</summary><pre>{JSON.stringify(audit, null, 2)}</pre></details>
            </>
          ) : (
            <p className="note">
              Compara Maker base, Maker adverso e Taker usando as mesmas regras
              do experimento.
            </p>
          )}
        </Panel>
      )}
    </>
  );
}
function Portfolio({ runs, execute, onOpen }) {
  const [ids, setIds] = useState([]),
    [result, setResult] = useState(null),
    [sharedBank, setSharedBank] = useState("");
  const validBank = sharedBank === "" || (Number.isFinite(Number(sharedBank)) && Number(sharedBank) > 0);
  return (
    <>
      <PageHeader
        title="Portfólio & comparação"
        text="Compare backtests registrados e a curva combinada."
      />
      <Panel
        title="Selecionar backtests"
        right={
          <button
            className="primary"
            disabled={!ids.length || !validBank}
            onClick={async () => {
              const r = await execute(() => api("/portfolio", {
                ids, shared_bank: sharedBank === "" ? null : Number(sharedBank),
              }));
              if (r) setResult(r);
            }}
          >
            Comparar selecionados
          </button>
        }
      >
        <label className="note">Banca compartilhada opcional (USDC){" "}
          <input type="number" min="0.01" step="any" value={sharedBank}
            onChange={(e) => { setSharedBank(e.target.value); setResult(null); }} />
        </label>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th></th>
                <th>Estratégia</th>
                <th>Operações</th>
                <th>P/L</th>
                <th>Yield</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Selecionar ${r.name}`}
                      checked={ids.includes(r.id)}
                      onChange={(e) => {
                        setResult(null);
                        setIds((v) =>
                          e.target.checked
                            ? [...v, r.id]
                            : v.filter((id) => id !== r.id),
                        );
                      }}
                    />
                  </td>
                  <td>{r.name}</td>
                  <td>{r.summary.total_bets}</td>
                  <td className={tone(r.summary.total_profit_usdc)}>
                    {num(r.summary.total_profit_usdc)}
                  </td>
                  <td>{pct(r.summary.yield_pct)}</td>
                  <td>
                    <button className="small-btn" onClick={() => onOpen(r.id)}>
                      Abrir ↗
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!runs.length && (
            <div className="no-data">Nenhum backtest registrado.</div>
          )}
        </div>
      </Panel>
      {result && (
        <>
          <PortfolioRisk risk={result.risk} strategies={result.strategies || []} />
          {result.shared_bank && <Panel title="Cenário de caixa compartilhado">
            <p className="note">{result.shared_bank.warning}</p>
            <p>Caixa inicial · {num(result.shared_bank.initial_bank)} USDC</p>
            <p>Caixa final · {num(result.shared_bank.final_cash)} USDC</p>
            <p>Operações aceitas · {result.shared_bank.accepted} · Recusadas por caixa · {result.shared_bank.rejected_cash}</p>
            <p>Capital máximo comprometido · {num(result.shared_bank.max_locked)} USDC</p>
            <p>P/L · {num(result.shared_bank.profit)} USDC · Drawdown · {num(result.shared_bank.max_drawdown)} USDC</p>
          </Panel>}
          <Panel title="Resultado combinado · bancas independentes">
            {result.summary && <Metrics r={result} />}
            <Curve points={result.equity} />
            {result.limitations?.map((t) => (
              <p className="note" key={t}>
                {t}
              </p>
            ))}
          </Panel>
          <Panel title="Desempenho individual">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Estratégia</th>
                    <th>Op.</th>
                    <th>Greens</th>
                    <th>Reds</th>
                    <th>P/L</th>
                    <th>Yield</th>
                    <th>Drawdown</th>
                  </tr>
                </thead>
                <tbody>
                  {(result.strategies || []).map((s, i) => (
                    <tr key={i}>
                      <td>{s.name}</td>
                      <td>{s.total_bets}</td>
                      <td>{s.greens}</td>
                      <td>{s.reds}</td>
                      <td className={tone(s.total_profit_usdc)}>
                        {num(s.total_profit_usdc)}
                      </td>
                      <td>{pct(s.yield_pct)}</td>
                      <td>{num(s.max_drawdown_usdc)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          <Panel
            title={`Correlação diária · ${result.correlation_days ?? 0} dias`}
          >
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Estratégia</th>
                    {(result.strategies || []).map((s, i) => (
                      <th key={i}>{s.name}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(result.correlation || []).map((row, i) => (
                    <tr key={i}>
                      <td>{result.strategies?.[i]?.name}</td>
                      {row.map((v, j) => (
                        <td key={j} className={tone(v)}>
                          {num(v)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="note">
              Correlação calculada sobre P/L diário observado de cada simulação,
              incluindo dias sem operações.
            </p>
          </Panel>
        </>
      )}
    </>
  );
}

function History({ execute }) {
  const [records, setRecords] = useState([]),
    [file, setFile] = useState(null),
    [currency, setCurrency] = useState("UNKNOWN"),
    [source, setSource] = useState("layback"),
    [version, setVersion] = useState(""),
    [selected, setSelected] = useState(null);
  useEffect(() => {
    execute(() => api("/realized")).then((r) => {
      if (r) setRecords(r);
    });
  }, []);
  async function upload() {
    if (!file) return;
    const data = await execute(async () => {
      const response = await fetch(
        `/api/realized/import?${new URLSearchParams({ currency, source, ...(version ? { version } : {}) })}`,
        { method: "POST", body: file },
      );
      const value = await response.json();
      if (!response.ok) throw Error(value.detail || "Erro ao importar.");
      return value;
    });
    if (data) {
      setSelected(data);
      setRecords((r) => [...r, data]);
      setFile(null);
    }
  }
  return (
    <>
      <PageHeader
        title="Histórico importado"
        text="Analise relatórios de operações Layback e compare seus indicadores históricos."
      />
      <Panel title="Importar relatório">
        <div className="toolbar">
          <input
            aria-label="Arquivo de operações"
            type="file"
            accept=".csv,.xlsx"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          <select
            aria-label="Moeda do relatório"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
          >
            {["UNKNOWN", "BRL", "USD", "USDC"].map((v) => (
              <option key={v} value={v}>
                {v === "UNKNOWN" ? "Não confirmada" : v}
              </option>
            ))}
          </select>
          <select aria-label="Origem do relatório" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="layback">Layback</option>
            <option value="tradeball">TradeBall</option>
            <option value="oddjusta">OddJusta</option>
          </select>
          <input aria-label="Versão informada" placeholder="Versão opcional" value={version} onChange={(e) => setVersion(e.target.value)} />
          <button className="primary" disabled={!file} onClick={upload}>
            Importar
          </button>
        </div>
        <p className="note">
          CSV ou Excel (aba Operações), colunas netPl e stake. A natureza real
          ou simulada e a moeda do relatório devem ser verificadas.
        </p>
      </Panel>
      <OperationRegistry execute={execute} api={api} />
      <Panel title="Relatórios importados">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Importação UTC</th>
                <th>Moeda</th>
                <th>Operações</th>
                <th>P/L líquido</th>
                <th>Yield</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => (
                <tr key={r.id}>
                  <td>{time(r.created_at)}</td>
                  <td>{r.currency}</td>
                  <td>{r.summary.operations}</td>
                  <td className={tone(r.summary.profit)}>
                    {num(r.summary.profit)}
                  </td>
                  <td>{pct(r.summary.yield_pct)}</td>
                  <td>
                    <button
                      className="small-btn"
                      onClick={() => setSelected(r)}
                    >
                      Abrir
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!records.length && (
            <div className="no-data">Nenhum relatório importado.</div>
          )}
        </div>
      </Panel>
      {selected && (
        <Panel title={`Relatório selecionado · ${selected.currency}`}>
          <div className="metrics">
            {[
              ["Operações", selected.summary.operations],
              ["P/L líquido", num(selected.summary.profit)],
              ["Yield", pct(selected.summary.yield_pct)],
              ["Comissão", num(selected.summary.commission)],
            ].map(([l, v]) => (
              <div className="metric" key={l}>
                <span>{l}</span>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          <p className="note">
            Linhas inválidas: {selected.invalid_rows} · Diferenças de
            reconciliação: {selected.reconciliation_differences} · Sem
            bruto/taxa: {selected.missing_gross_or_fee}
          </p>
          <p className="note">
            {selected.source} · {selected.date_range?.join(" a ")}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bot</th>
                  <th>Op.</th>
                  <th>Greens</th>
                  <th>Reds</th>
                  <th>Stake</th>
                  <th>P/L</th>
                  <th>Yield</th>
                </tr>
              </thead>
              <tbody>
                {selected.bots.map((b, i) => (
                  <tr key={i}>
                    <td>{b.name}</td>
                    <td>{b.operations}</td>
                    <td>{b.greens}</td>
                    <td>{b.reds}</td>
                    <td>{num(b.stake)}</td>
                    <td className={tone(b.profit)}>{num(b.profit)}</td>
                    <td>{pct(b.yield_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  );
}

function FootballCoverage({ catalog }) {
  const leagues = catalog?.football_results || [];
  if (!leagues.length) return null;
  return (
    <Panel
      title="Base complementar de futebol"
      right={<span className="tag">SEM VÍNCULO DE MERCADO</span>}
    >
      <div className="catalog-cards">
        <div>
          <span>Resultados históricos</span>
          <strong>
            {num(
              leagues.reduce((t, l) => t + l.matches, 0),
              0,
            )}
          </strong>
        </div>
        <div>
          <span>Competições</span>
          <strong>{leagues.length}</strong>
        </div>
        <div>
          <span>Jogos testáveis</span>
          <strong>{catalog.games}</strong>
        </div>
      </div>
      <p className="note">
        Os resultados e odds pré-jogo complementares ainda precisam de
        cruzamento com mercados Polymarket para execução do backtest.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Competição</th>
              <th>Partidas</th>
              <th>Sem placar HT</th>
            </tr>
          </thead>
          <tbody>
            {leagues.map((l) => (
              <tr key={l.league}>
                <td>{l.league}</td>
                <td>{num(l.matches, 0)}</td>
                <td>{num(l.missing_ht, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function App() {
  const [page, setPage] = useState("backtest"),
    [config, setConfig] = useState({ ...DEFAULT }),
    [catalog, setCatalog] = useState(null),
    [strategies, setStrategies] = useState([]),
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
      api("/strategies"),
      api("/backtests"),
    ]);
    if (values[0].status === "fulfilled") setCatalog(values[0].value);
    else setError(values[0].reason.message);
    if (values[1].status === "fulfilled") setStrategies(values[1].value);
    if (values[2].status === "fulfilled") setRuns(values[2].value);
    return values[2].status === "fulfilled" ? values[2].value : [];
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
      setNotice("Backtest registrado.");
      await refresh();
    }
  }
  async function save() {
    const result = await execute(() => api("/strategies", config));
    if (result) {
      setNotice("Estratégia salva como nova versão.");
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
    ["backtest", "▦", "Construtor"],
    ["reports", "▥", "Relatórios"],
    ["strategies", "▤", "Estratégias"],
    ["replay", "▷", "Replay"],
    ["optimize", "⌁", "Otimização"],
    ["portfolio", "▣", "Portfólio"],
    ["audit", "◎", "Auditoria"],
    ["history", "▧", "Histórico importado"],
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
        <div className="nav-label">PESQUISA</div>
        <nav>
          {nav.map(([id, icon, label]) => (
            <button
              className={page === id ? "active" : ""}
              onClick={() => {
                setPage(id);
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
                ? `${catalog.games} jogos · ${catalog.contracts} contratos`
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
          <div className="workspace">
            <StrategyForm
              config={config}
              setConfig={setConfig}
              catalog={catalog}
              run={run}
              save={save}
              busy={busy}
            />
            <div className="results-space">
              {report ? (
                <Report r={report} onReplay={replay} execute={execute} />
              ) : (
                <>
                  <PageHeader
                    title="Laboratório de estratégias"
                    text="Configure as regras, execute o backtest e explore os resultados."
                  />
                  <Panel title="Base histórica disponível">
                    <div className="catalog-cards">
                      <div>
                        <span>Partidas testáveis</span>
                        <strong>{catalog?.games ?? "—"}</strong>
                      </div>
                      <div>
                        <span>Contratos</span>
                        <strong>{catalog?.contracts ?? "—"}</strong>
                      </div>
                      <div>
                        <span>Candles</span>
                        <strong>{num(catalog?.candles, 0)}</strong>
                      </div>
                    </div>
                    <div className="source-info">
                      <b>{catalog?.source || "Polymarket"}</b>
                      <p>
                        {catalog?.period?.join(" a ") ||
                          "Período ainda não carregado"}
                      </p>
                      <p className="note">
                        Preços históricos de negociações por minuto. As
                        execuções são cenários simulados.
                      </p>
                    </div>
                  </Panel>
                  <FootballCoverage catalog={catalog} />
                  <SourceRegistryPanel api={api} />
                  <Empty
                    title="Nenhum backtest executado"
                    text="Defina os filtros de entrada e a gestão de banca no painel ao lado."
                  />
                  {runs.length > 0 && (
                    <Panel title="Backtests recentes">
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Estratégia</th>
                              <th>P/L</th>
                              <th></th>
                            </tr>
                          </thead>
                          <tbody>
                            {runs.slice(0, 5).map((r) => (
                              <tr key={r.id}>
                                <td>{r.name}</td>
                                <td
                                  className={tone(r.summary.total_profit_usdc)}
                                >
                                  {money(r.summary.total_profit_usdc)}
                                </td>
                                <td>
                                  <button
                                    className="small-btn"
                                    onClick={() => open(r.id)}
                                  >
                                    Abrir ↗
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Panel>
                  )}
                </>
              )}
            </div>
          </div>
        )}
        {page === "reports" && (
          <div className="page">
            <div className="toolbar">
              <select
                value={report?.id || ""}
                onChange={(e) => open(e.target.value)}
                aria-label="Backtest selecionado"
              >
                <option value="">Selecione um backtest</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} · {time(r.created_at)}
                  </option>
                ))}
              </select>
              {report && (
                <button
                  className="secondary"
                  onClick={() => {
                    setConfig({ ...DEFAULT, ...report.config });
                    setPage("backtest");
                  }}
                >
                  Editar e testar variante
                </button>
              )}
            </div>
            {report ? (
              <Report
                key={report.id}
                r={report}
                onReplay={replay}
                execute={execute}
              />
            ) : (
              <Empty
                title="Nenhum relatório selecionado"
                text="Escolha um backtest registrado ou execute uma estratégia."
                action={
                  <button
                    className="primary"
                    onClick={() => setPage("backtest")}
                  >
                    Abrir construtor
                  </button>
                }
              />
            )}
          </div>
        )}
        {page === "strategies" && (
          <div className="page">
            <PageHeader
              title="Estratégias"
              text="Configurações salvas e variantes versionadas por registro."
              action={
                <button
                  className="primary"
                  onClick={() => {
                    setConfig({ ...DEFAULT });
                    setPage("backtest");
                  }}
                >
                  + Nova estratégia
                </button>
              }
            />
            <Panel
              title="Biblioteca"
              right={
                <label className="secondary file-import">
                  Importar JSON
                  <input
                    type="file"
                    accept=".json,application/json"
                    onChange={async (e) => {
                      try {
                        const file = e.target.files?.[0];
                        if (file) {
                          const value = JSON.parse(await file.text());
                          setConfig({ ...DEFAULT, ...(value.config || value) });
                          setPage("backtest");
                        }
                      } catch (err) {
                        setError(err.message);
                      }
                    }}
                  />
                </label>
              }
            >
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Nome</th>
                      <th>Mercado</th>
                      <th>Lado</th>
                      <th>Criada UTC</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {strategies.map((s) => (
                      <tr key={s.id}>
                        <td>{s.config.name}</td>
                        <td>{MARKETS[s.config.market]}</td>
                        <td>{s.config.side}</td>
                        <td>{time(s.created_at)}</td>
                        <td className="inline">
                          <button
                            className="small-btn"
                            onClick={() => {
                              setConfig({ ...DEFAULT, ...s.config });
                              setPage("backtest");
                            }}
                          >
                            Editar ↗
                          </button>
                          <button
                            className="small-btn"
                            onClick={() =>
                              download(`${s.config.name}.json`, s.config)
                            }
                          >
                            Exportar
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!strategies.length && (
                  <div className="no-data">Nenhuma estratégia salva.</div>
                )}
              </div>
            </Panel>
          </div>
        )}
        {page === "replay" && (
          <div className="page">
            <Replay
              game={game}
              market={replayMarket}
              setGame={setGame}
              setMarket={setReplayMarket}
              execute={execute}
            />
          </div>
        )}
        {page === "optimize" && (
          <div className="page">
            <Optimize config={config} execute={execute} />
          </div>
        )}
        {page === "portfolio" && (
          <div className="page">
            <Portfolio runs={runs} execute={execute} onOpen={open} />
          </div>
        )}
        {page === "audit" && (
          <div className="page">
            <Auditor r={report} execute={execute} />
          </div>
        )}
        {page === "history" && (
          <div className="page">
            <History execute={execute} />
          </div>
        )}
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
