import React from "react";

export default function PortfolioRisk({ risk, strategies }) {
  if (!risk) return null;
  const format = (value) => value == null ? "—" : Number(value).toFixed(2);
  return (
    <>
      <section className="panel">
        <h2>Sobreposição de partidas</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Estratégia</th>{strategies.map((s, i) => <th key={i}>{s.name}</th>)}</tr></thead>
            <tbody>{risk.game_overlap.map((row, i) => (
              <tr key={i}><td>{strategies[i]?.name}</td>{row.map((cell, j) => (
                <td key={j}>{cell.intersection} / {cell.union}</td>
              ))}</tr>
            ))}</tbody>
          </table>
        </div>
        <p className="note">Partidas em comum sobre a união das partidas. Simultaneidade considera posições abertas no mesmo jogo.</p>
        <div className="table-wrap"><table>
          <thead><tr><th>Estratégia</th>{strategies.map((s, i) => <th key={i}>{s.name}</th>)}</tr></thead>
          <tbody>{risk.simultaneous_games.map((row, i) => <tr key={i}>
            <td>{strategies[i]?.name}</td>{row.map((n, j) => <td key={j}>{n}</td>)}
          </tr>)}</tbody>
        </table></div>
      </section>
      <section className="panel">
        <h2>Cenários de peso</h2>
        <div className="table-wrap"><table>
          <thead><tr><th>Estratégia</th><th>Peso</th><th>Resultado</th><th>Drawdown</th></tr></thead>
          <tbody>{risk.weight_scenarios.map((scenario, i) => <tr key={i}>
            <td>{strategies[scenario.strategy_index]?.name}</td><td>{scenario.weight}×</td>
            <td>{format(scenario.result?.profit)}</td><td>{format(scenario.result?.max_drawdown)}</td>
          </tr>)}</tbody>
        </table></div>
        {risk.bootstrap && <p className="note">
          Bootstrap por partida · {risk.bootstrap.paths} trajetórias · semente {risk.bootstrap.seed}.
          Resultado P05/P50/P95 {format(risk.bootstrap.profit_p05)} / {format(risk.bootstrap.profit_p50)} / {format(risk.bootstrap.profit_p95)}.
          Drawdown P95 {format(risk.bootstrap.drawdown_p95)}.
        </p>}
        {risk.limitations.map((note) => <p className="note" key={note}>{note}</p>)}
      </section>
    </>
  );
}
