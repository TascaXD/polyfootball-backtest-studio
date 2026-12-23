import React, { useState } from "react";

export default function ExpectationPanel({ execute, api }) {
  const [result, setResult] = useState(null);
  async function load(file) {
    if (!file) return;
    const data = await execute(async () => {
      const input = JSON.parse(await file.text());
      return api("/expectations", { operations: Array.isArray(input) ? input : input.operations });
    });
    if (data) setResult(data);
  }
  const format = (n) => n == null ? "—" : Number(n).toFixed(3);
  return <section className="panel">
    <header className="panel-head"><h2>Real × esperado</h2>
      <label className="secondary file-import">Importar previsões JSON
        <input type="file" accept=".json,application/json" onChange={(e) => load(e.target.files?.[0])} />
      </label>
    </header>
    <p className="note">Informe probability, training_cutoff, forecast_at, entry_at, payoff_1 e payoff_0 líquidos. Para liquidações, informe outcome 0 ou 1. Datas precisam de fuso.</p>
    {result && <>
      <p>Esperado liquidado {format(result.settled_expected)} · Realizado {format(result.realized)} · Brier {format(result.brier)}</p>
      {result.monte_carlo && <div className="note">
        <p>Monte Carlo · {result.monte_carlo.paths} trajetórias · Semente {result.monte_carlo.seed}</p>
        <p>P/L P05 {format(result.monte_carlo.profit_p05)} · P50 {format(result.monte_carlo.profit_p50)} · P95 {format(result.monte_carlo.profit_p95)}</p>
        <p>Drawdown P50 {format(result.monte_carlo.drawdown_p50)} · P95 {format(result.monte_carlo.drawdown_p95)}</p>
        <p>{result.monte_carlo.warning}</p>
      </div>}
      <div className="table-wrap"><table>
        <thead><tr><th>Faixa de probabilidade</th><th>Operações</th><th>Previsão média</th><th>Frequência</th></tr></thead>
        <tbody>{result.calibration_bins.filter((b) => b.count).map((b) => <tr key={b.lower}>
          <td>{b.lower}–{b.upper}</td><td>{b.count}</td><td>{format(b.mean_probability)}</td><td>{format(b.frequency)}</td>
        </tr>)}</tbody>
      </table></div>
    </>}
  </section>;
}
