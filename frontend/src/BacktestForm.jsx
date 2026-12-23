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

export default function BacktestForm({ config, setConfig, catalog, markets, run, reset, busy }) {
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
  return <form className="simple-form" onSubmit={e => { e.preventDefault(); run(); }}>
    <div className="simple-heading"><div><span className="eyebrow">SIMULAÇÃO HISTÓRICA</span>
      <h1>Novo backtest</h1><p>Configure a entrada, os filtros e a saída. Depois consulte o relatório.</p></div>
      <button type="button" className="secondary" onClick={reset}>Limpar</button></div>
    <section className="form-card"><h2>1. Mercado e entrada</h2>
      <div className="simple-grid">
        <Field label="Nome do backtest" wide><input required value={config.name} onChange={e => set("name", e.target.value)} /></Field>
        <Field label="Plataforma" wide><select value="polymarket" onChange={() => {}}>
          <option value="polymarket">Polymarket</option><option value="layback" disabled>Layback · sem histórico de odds disponível</option>
        </select></Field>
        {select("market", "Mercado / seleção", markets, true)}
        {select("side", "Direção", { BACK: "BACK · a favor", LAY: "LAY · posição oposta" })}
        <Field label="Placar na entrada"><input value={config.score || ""} placeholder="Todos ou 0-0,1-1" onChange={e => set("score", e.target.value)} /></Field>
        {number("min_minute", "Minuto inicial", 1, 90, 1)}
        {number("max_minute", "Minuto final", 1, 90, 1)}
        {number("min_odd", "Odd mínima", 1.01, 100, 0.01)}
        {number("max_odd", "Odd máxima", 1.01, 100, 0.01)}
      </div>
      <p className="help-text">Na Polymarket, LAY simula a compra do resultado oposto. Os preços e a execução são aproximados.</p>
    </section>
    <section className="form-card"><h2>2. Gestão e saída</h2>
      <div className="simple-grid">
        {number("initial_bank", "Banca inicial (USDC)", 0.01, undefined, 0.01)}
        {select("stake_mode", "Gestão da entrada", { FIXED_USDC: "Valor fixo", PCT_BANK: "% da banca" })}
        {number("stake", config.stake_mode === "PCT_BANK" ? "Valor em risco (% da banca)" : "Valor em risco (USDC)", 0.01,
          config.stake_mode === "PCT_BANK" ? 100 : undefined, 0.01)}
        {select("order_type", "Ordem simulada", { TAKER: "Taker · imediata", MAKER: "Maker · limitada" })}
        {select("exit_mode", "Saída", { SETTLEMENT: "Liquidação", MINUTE: "Por minuto",
          GOAL: "Após qualquer gol", STOP: "Variação do preço" }, true)}
        {config.exit_mode === "MINUTE" && number("exit_minute", "Minuto de saída", 1, 90, 1)}
        {config.exit_mode === "STOP" && <>
          {number("stop_loss_pct", "Queda do preço (%)", 0, 100)}
          {number("take_profit_pct", "Alta do preço (%)", 0)}
        </>}
        {number("stop_red_daily", "Limite de perda diária (USDC)", 0.01, undefined, 0.01, true)}
      </div>
    </section>
    <section className="form-card"><h2>3. Filtros e período</h2>
      <div className="simple-grid">
        {["start_date", "end_date"].map((k, i) => <Field key={k} label={i ? "Data final (UTC)" : "Data inicial (UTC)"}>
          <input type="date" value={config[k] || ""} onChange={e => set(k, e.target.value)} /></Field>)}
        {!!catalog?.statistics_providers?.length && <Field label="Fonte de estatísticas" wide>
          <select value={config.statistics_provider || ""} onChange={e => set("statistics_provider", e.target.value || null)}>
            <option value="">Sem fonte adicional</option>
            {catalog.statistics_providers.map(p => <option key={p}>{p}</option>)}
          </select></Field>}
      </div>
      <details className="simple-details" open={!!(config.rules.length || config.rule_groups.length) || undefined}>
        <summary>Condições de entrada</summary>
        <p className="help-text">Todas as condições principais devem ser atendidas. Grupos adicionais são alternativas entre si.</p>
        {ruleRows(config.rules, null)}
        <button type="button" className="secondary" onClick={() => set("rules", [...config.rules, newRule()])}>+ Condição</button>
        {config.rule_groups.map((g, i) => <div className="filter-group" key={i}>
          <strong>Grupo alternativo {i + 1}</strong>{ruleRows(g, i)}
          <button type="button" className="secondary" onClick={() =>
            set("rule_groups", config.rule_groups.map((v, j) => j === i ? [...v, newRule()] : v))}>+ Condição no grupo</button>
          <button type="button" className="plain" onClick={() => set("rule_groups", config.rule_groups.filter((_, j) => j !== i))}>Remover grupo</button>
        </div>)}
        <button type="button" className="plain" onClick={() => set("rule_groups", [...config.rule_groups, [newRule()]])}>+ Grupo alternativo</button>
      </details>
      <details className="simple-details">
        <summary>Times e competições</summary>
        <div className="simple-grid">
          {[["teams", "Incluir times", catalog?.teams], ["exclude_teams", "Excluir times", catalog?.teams],
            ["include_leagues", "Incluir competições", catalog?.leagues], ["exclude_leagues", "Excluir competições", catalog?.leagues]]
            .map(([k, label, options]) => <PickList key={k} label={label} options={options || []}
              value={config[k] || []} onChange={v => set(k, v)} />)}
        </div>
      </details>
      <details className="simple-details">
        <summary>Estatísticas e fórmulas</summary>
        {Object.entries(config.indicators).map(([name, expr]) => <div className="formula-row" key={name}>
          <Field label={name}><input value={expr} onChange={e => set("indicators", { ...config.indicators, [name]: e.target.value })} /></Field>
          <button type="button" className="plain" onClick={() => {
            const used = [...config.rules, ...config.rule_groups.flat()].some(r => r.field === name) ||
              Object.entries(config.indicators).some(([k, v]) => k !== name && new RegExp(`\\b${name}\\b`).test(v));
            if (used) { setFormulaError("Remova primeiro as referências ao indicador."); return; }
            set("indicators", Object.fromEntries(Object.entries(config.indicators).filter(([k]) => k !== name)));
          }}>Remover</button>
        </div>)}
        <div className="simple-grid">
          <Field label="Nome do indicador"><input value={formulaName} onChange={e => setFormulaName(e.target.value)} /></Field>
          <Field label="Fórmula"><input value={formula} placeholder="score_h + score_a" onChange={e => setFormula(e.target.value)} /></Field>
        </div>
        <button type="button" className="secondary" onClick={addFormula}>Adicionar indicador</button>
        {formulaError && <p role="alert">{formulaError}</p>}
        <p className="help-text">Use os nomes dos campos nas fórmulas. Dados ausentes não satisfazem condições.</p>
      </details>
    </section>
    <details className="form-card simple-details">
      <summary>Premissas técnicas da simulação</summary>
      <p className="help-text">Ajustes do simulador. Não representam necessariamente opções do robô.</p>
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
    <div className="simple-actions"><span className="help-text">Somente dados históricos disponíveis. Execução hipotética.</span>
      <button type="submit" className="primary" disabled={busy}>{busy ? "Executando…" : "Executar backtest"}</button></div>
  </form>;
}
