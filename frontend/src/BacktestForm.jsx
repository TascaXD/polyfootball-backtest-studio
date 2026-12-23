import React, { useState } from "react";

const fieldLabels = {
  minute: "Minuto", score_h: "Gols do mandante", score_a: "Gols do visitante",
  score_total: "Total de gols", odd_decimal: "Odd", liquidity: "Volume na barra",
  volume_contracts: "Contratos negociados",
};
const operators = { ">=": "Maior ou igual", "<=": "Menor ou igual", ">": "Maior que",
  "<": "Menor que", "==": "Igual a", "!=": "Diferente de", between: "Entre" };

function Field({ label, children, wide = false }) {
  return <label className={wide ? "input-field wide" : "input-field"}><span>{label}</span>{children}</label>;
}

function PickList({ label, options, value, onChange }) {
  const [query, setQuery] = useState("");
  const filtered = options.filter(x => x.toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  return <div className="pick-list">
    <strong>{label} {value.length > 0 && `· ${value.length} selecionados`}</strong>
    <input aria-label={`Buscar ${label}`} placeholder="Buscar…" value={query} onChange={e => setQuery(e.target.value)} />
    <div className="pick-options">{filtered.map(x => <label key={x}>
      <input type="checkbox" checked={value.includes(x)} onChange={e =>
        onChange(e.target.checked ? [...value, x] : value.filter(v => v !== x))} /> {x}
    </label>)}
      {!filtered.length && <small>Nenhuma opção encontrada.</small>}
    </div>
    {!!value.length && <button type="button" className="plain" onClick={() => onChange([])}>Limpar seleção</button>}
  </div>;
}

export function validateForm(c) {
  const numeric = [
    ["min_minute", 1, 90, "entry"], ["max_minute", 1, 90, "entry"],
    ["min_odd", 1.01, 100, "entry"], ["max_odd", 1.01, 100, "entry"],
    ["initial_bank", 0.01, Infinity, "management"],
    ["stake", 0.01, c.stake_mode === "PCT_BANK" ? 100 : Infinity, "management"],
    ["spread_pct", 0, 50, "settings"], ["latency_seconds", 0, 120, "settings"],
    ["max_price_age_min", 1, 15, "settings"], ["max_state_age_min", 1, 15, "settings"],
    ["fee_rate", 0, 1, "settings"], ["builder_fee_pct", 0, 100, "settings"],
    ...(c.order_type === "MAKER" ? [["ttl_min", 1, 15, "settings"], ["maker_adverse_pct", 0, 100, "settings"]] : []),
    ...(c.exit_mode === "MINUTE" ? [["exit_minute", 1, 90, "exit"]] : []),
    ...(c.exit_mode === "STOP" ? [["stop_loss_pct", 0, 100, "exit"], ["take_profit_pct", 0, Infinity, "exit"]] : []),
  ];
  for (const [key, min, max, tab] of numeric) {
    if (typeof c[key] !== "number" || !Number.isFinite(c[key]) || c[key] < min || c[key] > max)
      return { tab, message: "Revise o valor de " + key + "." };
  }
  if (!c.name?.trim()) return { tab: "entry", message: "Informe um nome para o backtest." };
  if (c.min_minute > c.max_minute || c.min_odd > c.max_odd)
    return { tab: "entry", message: "O limite inicial deve ser menor ou igual ao final." };
  if (c.score && !c.score.split(",").every(s => /^\d+[-xX]\d+$/.test(s.trim())))
    return { tab: "score", message: "Use placares como 0-0,1-1." };
  if (c.start_date && c.end_date && c.start_date > c.end_date)
    return { tab: "history", message: "A data inicial deve preceder a data final." };
  for (const rule of [...c.rules, ...c.rule_groups.flat()]) {
    const values = Array.isArray(rule.value) ? rule.value : [rule.value];
    if (values.some(v => typeof v !== "number" || !Number.isFinite(v)) ||
      (rule.op === "between" && (values.length !== 2 || values[0] > values[1])))
      return { tab: "statistics", message: "Revise os valores das condições." };
  }
  for (const [key, tab] of [["stop_red_daily", "management"], ["limit_games", "settings"]]) {
    if (c[key] != null && (!Number.isFinite(c[key]) || c[key] <= 0))
      return { tab, message: "Revise o valor de " + key + "." };
  }
  return null;
}

export default function BacktestForm({ config, setConfig, catalog, markets, run, reset, busy, capabilities, initialTab = "entry" }) {
  const set = (key, value) => setConfig(c => ({ ...c, [key]: value }));
  const number = (key, label, min, max, step = "any", optional = false) =>
    <Field label={label}><input type="number" value={config[key] ?? ""} min={min} max={max}
      step={step} required={!optional} onChange={e => set(key, e.target.value === "" ? null : Number(e.target.value))} /></Field>;
  const select = (key, label, options, wide = false) =>
    <Field label={label} wide={wide}><select value={config[key] ?? ""} onChange={e => set(key, e.target.value)}>
      {Object.entries(options).map(([v, text]) => <option value={v} key={v}>{text}</option>)}
    </select></Field>;
  const fields = Object.fromEntries([...new Set([
    ...(catalog?.available_stats || Object.keys(fieldLabels)),
    ...(catalog?.statistics_fields?.[config.statistics_provider] || []), ...Object.keys(config.indicators || {}),
  ])].map(k => [k, fieldLabels[k] || k]));
  const newRule = () => ({ field: Object.keys(fields)[0] || "minute", op: ">=", value: 0 });
  const updateRule = (group, index, patch) => {
    const update = rules => rules.map((r, i) => i === index ? { ...r, ...patch } : r);
    if (group === null) set("rules", update(config.rules));
    else set("rule_groups", config.rule_groups.map((g, i) => i === group ? update(g) : g));
  };
  const removeRule = (group, index) => {
    if (group === null) set("rules", config.rules.filter((_, i) => i !== index));
    else set("rule_groups", config.rule_groups.map((g, i) => i === group
      ? g.filter((_, j) => j !== index) : g).filter(g => g.length));
  };
  const ruleRows = (rules, group) => rules.map((rule, index) => {
    const range = Array.isArray(rule.value);
    const value = range ? rule.value : [rule.value];
    return <div className="filter-row" key={index}>
      <Field label="Campo"><select value={rule.field} onChange={e => updateRule(group, index, { field: e.target.value })}>
        {Object.entries({ ...fields, ...(fields[rule.field] ? {} : { [rule.field]: rule.field }) }).map(([v, l]) =>
          <option key={v} value={v}>{l}</option>)}
      </select></Field>
      <Field label="Condição"><select value={rule.op} onChange={e => updateRule(group, index,
        { op: e.target.value, value: e.target.value === "between" ? [0, 1] : 0 })}>
        {Object.entries(operators).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select></Field>
      {value.map((v, n) => <Field key={n} label={range ? (n ? "Até" : "De") : "Valor"}>
        <input type="number" step="any" required value={v} onChange={e => {
          const next = [...value]; next[n] = e.target.value === "" ? "" : Number(e.target.value);
          updateRule(group, index, { value: range ? next : next[0] });
        }} />
      </Field>)}
      <button type="button" className="plain" aria-label="Remover condição" onClick={() => removeRule(group, index)}>×</button>
    </div>;
  });
  const [formulaName, setFormulaName] = useState("");
  const [formula, setFormula] = useState("");
  const [formulaError, setFormulaError] = useState("");
  function addFormula() {
    if (!/^[A-Za-z_][A-Za-z_0-9]*$/.test(formulaName) || !formula.trim() ||
      Object.hasOwn(fields, formulaName)) {
      setFormulaError("Use um nome único sem espaços e informe uma fórmula."); return;
    }
    set("indicators", { ...config.indicators, [formulaName]: formula });
    setFormulaName(""); setFormula(""); setFormulaError("");
  }
  const [tab, setTab] = useState(initialTab);
  const [validation, setValidation] = useState("");
  const tabs = [
    ["entry", "Entrada"], ["management", "Gestão"], ["score", "Placar"],
    ["statistics", "Estatísticas"], ["history", "Histórico"], ["teams", "Times e ligas"],
    ["exit", "Saída"], ["settings", "Configurações"],
  ];
  const tabIndex = tabs.findIndex(([id]) => id === tab);
  const scores = (config.score || "").split(",").map(s => s.trim().replace(/[xX]/g, "-")).filter(Boolean);
  function toggleScore(score) {
    set("score", (scores.includes(score) ? scores.filter(s => s !== score) : [...scores, score]).join(","));
  }
  function submit(e) {
    e.preventDefault();
    const problem = validateForm(config);
    if (problem) {
      setTab(problem.tab); setValidation(problem.message); return;
    }
    setValidation(""); run();
  }
  function changeTab(id) { setTab(id); setValidation(""); }
  const cap = capabilities?.categories?.find(c => c.id === tab);
  const summary = [
    ["Mercado", markets[config.market] || config.market],
    ["Direção", config.side],
    ["Entrada", config.min_minute + "–" + config.max_minute + " min"],
    ["Odd", config.min_odd + "–" + config.max_odd],
    ["Placar", scores.join(", ") || "Todos"],
    ["Gestão", config.stake + (config.stake_mode === "PCT_BANK" ? "% da banca" : " USDC em risco")],
    ["Banca", config.initial_bank + " USDC"],
    ["Condições", String(config.rules.length + config.rule_groups.flat().length)],
    ["Saída", { SETTLEMENT: "Liquidação", MINUTE: "Minuto " + config.exit_minute,
      GOAL: "Qualquer gol", STOP: "Variação do preço" }[config.exit_mode]],
    ["Período", (config.start_date || "Início da base") + " até " + (config.end_date || "Fim da base")],
  ];
  return <form className="simple-form tabbed-form" noValidate onSubmit={submit}>
    <div className="simple-heading"><div><span className="eyebrow">SIMULAÇÃO HISTÓRICA</span>
      <h1>Novo backtest</h1><p>Configure a simulação e acompanhe o resumo.</p></div>
      <button type="button" className="secondary" onClick={() => {
        reset(); changeTab("entry"); setFormulaError(""); setFormulaName(""); setFormula("");
      }}>Limpar</button></div>
    <div className="builder-layout">
      <div className="form-card tabbed-content">
        <div className="builder-tabs" role="tablist" aria-label="Seções da configuração">
          {tabs.map(([id, label], i) => <button type="button" role="tab" id={"tab-" + id}
            aria-selected={tab === id} aria-controls={"panel-" + id} tabIndex={tab === id ? 0 : -1}
            key={id} className={tab === id ? "active" : ""} onClick={() => changeTab(id)}
            onKeyDown={e => {
              const next = e.key === "ArrowRight" ? (i + 1) % tabs.length :
                e.key === "ArrowLeft" ? (i + tabs.length - 1) % tabs.length :
                e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
              if (next < 0) return;
              e.preventDefault(); changeTab(tabs[next][0]);
              document.getElementById("tab-" + tabs[next][0])?.focus();
            }}>{label}</button>)}
        </div>
        <section role="tabpanel" id={"panel-" + tab} aria-labelledby={"tab-" + tab} className="tab-content">
          <h2>{tabs[tabIndex][1]}</h2>
          {validation && <p role="alert" className="warning">{validation}</p>}
          {tab === "entry" && <>
            <div className="simple-grid">
              <Field label="Nome do backtest" wide><input value={config.name} onChange={e => set("name", e.target.value)} /></Field>
              <Field label="Plataforma" wide><select value="polymarket" onChange={() => {}}>
                <option value="polymarket">Polymarket</option><option value="layback" disabled>Layback · sem odds históricas integradas</option>
              </select></Field>
              {select("market", "Mercado / seleção", markets, true)}
              {select("side", "Direção", { BACK: "BACK · a favor", LAY: "LAY · posição oposta" })}
              {select("order_type", "Ordem simulada", { TAKER: "Taker · imediata", MAKER: "Maker · limitada" })}
              {number("min_minute", "Minuto inicial", 1, 90, 1)}
              {number("max_minute", "Minuto final", 1, 90, 1)}
              {number("min_odd", "Odd mínima", 1.01, 100, 0.01)}
              {number("max_odd", "Odd máxima", 1.01, 100, 0.01)}
            </div>
            <p className="help-text">LAY na Polymarket simula a compra do resultado oposto. A execução usa barras de negócios.</p>
          </>}
          {tab === "management" && <div className="simple-grid">
            {number("initial_bank", "Banca inicial (USDC)", 0.01, undefined, 0.01)}
            {select("stake_mode", "Gestão", { FIXED_USDC: "Valor fixo", PCT_BANK: "% da banca" })}
            {number("stake", config.stake_mode === "PCT_BANK" ? "Valor em risco (% da banca)" : "Valor em risco (USDC)",
              0.01, config.stake_mode === "PCT_BANK" ? 100 : undefined, 0.01)}
            {number("stop_red_daily", "Limite de perda diária (USDC)", 0.01, undefined, 0.01, true)}
          </div>}
          {tab === "score" && <>
            <p className="help-text">Selecione os placares permitidos. Sem seleção, todos são aceitos.</p>
            <div className="score-picker">{["0-0", "1-0", "0-1", "1-1", "2-0", "0-2", "2-1", "1-2", "2-2"].map(s =>
              <button type="button" key={s} aria-pressed={scores.includes(s)}
                className={scores.includes(s) ? "active" : ""} onClick={() => toggleScore(s)}>{s}</button>)}</div>
            <Field label="Lista de placares"><input value={config.score || ""} placeholder="0-0,1-1"
              onChange={e => set("score", e.target.value)} /></Field>
          </>}
          {tab === "statistics" && <>
            {!!catalog?.statistics_providers?.length && <Field label="Fonte de estatísticas">
              <select value={config.statistics_provider || ""} onChange={e => set("statistics_provider", e.target.value || null)}>
                <option value="">Sem fonte adicional</option>{catalog.statistics_providers.map(p => <option key={p}>{p}</option>)}
              </select></Field>}
            <p className="help-text">Condições principais são obrigatórias. Entre grupos alternativos, basta um grupo passar.</p>
            {ruleRows(config.rules, null)}
            <button type="button" className="secondary" onClick={() => set("rules", [...config.rules, newRule()])}>+ Condição</button>
            {config.rule_groups.map((g, i) => <div className="filter-group" key={i}>
              <strong>Grupo alternativo {i + 1}</strong>{ruleRows(g, i)}
              <button type="button" className="secondary" onClick={() => set("rule_groups",
                config.rule_groups.map((v, j) => j === i ? [...v, newRule()] : v))}>+ Condição no grupo</button>
              <button type="button" className="plain" onClick={() => set("rule_groups", config.rule_groups.filter((_, j) => j !== i))}>Remover grupo</button>
            </div>)}
            <button type="button" className="plain" onClick={() => set("rule_groups", [...config.rule_groups, [newRule()]])}>+ Grupo alternativo</button>
            <details className="simple-details"><summary>Indicadores personalizados</summary>
              {Object.entries(config.indicators).map(([name, expr]) => <div className="formula-row" key={name}>
                <Field label={name}><input value={expr} onChange={e => set("indicators", { ...config.indicators, [name]: e.target.value })} /></Field>
                <button type="button" className="plain" onClick={() => {
                  const used = [...config.rules, ...config.rule_groups.flat()].some(r => r.field === name) ||
                    Object.entries(config.indicators).some(([k, v]) => k !== name && new RegExp("\\b" + name + "\\b").test(v));
                  if (used) { setFormulaError("Remova primeiro as referências ao indicador."); return; }
                  setFormulaError(""); set("indicators", Object.fromEntries(Object.entries(config.indicators).filter(([k]) => k !== name)));
                }}>Remover</button></div>)}
              <div className="simple-grid">
                <Field label="Nome do indicador"><input value={formulaName} onChange={e => setFormulaName(e.target.value)} /></Field>
                <Field label="Fórmula"><input value={formula} placeholder="score_h + score_a" onChange={e => setFormula(e.target.value)} /></Field>
              </div>
              <button type="button" className="secondary" onClick={addFormula}>Adicionar indicador</button>
              {formulaError && <p role="alert">{formulaError}</p>}
            </details>
          </>}
          {tab === "history" && <>
            <div className="simple-grid">
              {["start_date", "end_date"].map((k, i) => <Field key={k} label={i ? "Data final (UTC)" : "Data inicial (UTC)"}>
                <input type="date" value={config[k] || ""} onChange={e => set(k, e.target.value)} /></Field>)}
            </div>
            <p className="help-text">Filtros por jogos anteriores, mando e competição ainda não são calculados pelo simulador. Consulte a disponibilidade abaixo.</p>
          </>}
          {tab === "teams" && <div className="simple-grid">
            {[["teams", "Incluir times", catalog?.teams], ["exclude_teams", "Excluir times", catalog?.teams],
              ["include_leagues", "Incluir competições", catalog?.leagues], ["exclude_leagues", "Excluir competições", catalog?.leagues]]
              .map(([k, label, options]) => <PickList key={k} label={label} options={options || []}
                value={config[k] || []} onChange={v => set(k, v)} />)}
          </div>}
          {tab === "exit" && <div className="simple-grid">
            {select("exit_mode", "Tipo de saída", { SETTLEMENT: "Liquidação", MINUTE: "Por minuto",
              GOAL: "Após qualquer gol", STOP: "Variação do preço" }, true)}
            {config.exit_mode === "MINUTE" && number("exit_minute", "Minuto de saída", 1, 90, 1)}
            {config.exit_mode === "STOP" && <>
              {number("stop_loss_pct", "Queda do preço (%)", 0, 100)}
              {number("take_profit_pct", "Alta do preço (%)", 0)}
            </>}
            <p className="help-text wide">A saída antecipada usa uma venda simulada. Não há book histórico de saída.</p>
          </div>}
          {tab === "settings" && <>
            <details className="simple-details"><summary>Premissas técnicas da simulação</summary>
              <p className="help-text">Ajustes do simulador. Podem não existir no robô.</p>
              <div className="simple-grid">
                {number("spread_pct", "Spread simulado (%)", 0, 50)}
                {number("latency_seconds", "Latência (s)", 0, 120, 1)}
                {config.order_type === "MAKER" && number("ttl_min", "Validade da ordem (min)", 1, 15, 1)}
                {number("max_price_age_min", "Idade máxima do preço (min)", 1, 15, 1)}
                {number("max_state_age_min", "Idade máxima do estado (min)", 1, 15, 1)}
                {number("fee_rate", "Coeficiente de taxa", 0, 1, 0.001)}
                {number("builder_fee_pct", "Taxa adicional (%)", 0, 100)}
                {config.order_type === "MAKER" && number("maker_adverse_pct", "Cenário adverso maker (%)", 0, 100)}
                {select("min_policy", "Ordem abaixo do mínimo", { REJECT: "Rejeitar", ADJUST: "Ajustar" })}
                {number("limit_games", "Limite de partidas", 1, undefined, 1, true)}
              </div>
            </details>
          </>}
          {cap && <details className="capability-details"><summary>Disponibilidade dos campos</summary>
            <ul>{cap.fields.map(f => <li key={f.id}><strong>{f.label}</strong>
              <span className={"cap-badge " + f.status}>{{ supported: "Disponível", partial: "Parcial", unavailable: "Indisponível" }[f.status]}</span>
              <small>{f.detail}</small></li>)}</ul>
          </details>}
        </section>
        <div className="tab-navigation">
          <button type="button" className="secondary" disabled={tabIndex === 0} onClick={() => changeTab(tabs[tabIndex - 1][0])}>Anterior</button>
          <span>{tabIndex + 1} de {tabs.length}</span>
          <button type="button" className="secondary" disabled={tabIndex === tabs.length - 1} onClick={() => changeTab(tabs[tabIndex + 1][0])}>Próxima</button>
        </div>
      </div>
      <aside className="form-summary" aria-label="Resumo da configuração">
        <h2>Resumo</h2><p className="help-text">Atualizado durante a edição.</p>
        <dl>{summary.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        <button type="submit" className="primary" disabled={busy}>{busy ? "Executando…" : "Executar backtest"}</button>
        <p className="help-text">Execução hipotética com dados históricos disponíveis.</p>
      </aside>
    </div>
  </form>;
}
