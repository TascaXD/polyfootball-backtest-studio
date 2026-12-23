import React, { useState } from 'react';

export default function PregamePanel({ api, inventory }) {
  const [config, setConfig] = useState({ selection: 'HOME', min_odd: 1.01, max_odd: 100,
    stake: 5, league: '', start: '', end: '' });
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  function change(key, value) {
    setConfig(c => ({ ...c, [key]: value }));
    setResult(null);
  }
  async function run(event) {
    event.preventDefault(); setBusy(true); setError(''); setResult(null);
    try { setResult(await api('/pregame/backtest', config)); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <section className="panel">
    <h2>Backtest pré-jogo</h2>
    <p className="note">{inventory?.games ?? 0} jogos com odds de fechamento Football-Data. Pesquisa indicativa 1X2, sem dados ao vivo ou livro de ofertas.</p>
    <form onSubmit={run}>
      <div className="grid">
        <label className="field">Seleção<select value={config.selection} onChange={e => change('selection', e.target.value)}>
          <option value="HOME">Mandante</option><option value="DRAW">Empate</option><option value="AWAY">Visitante</option>
        </select></label>
        <label className="field">Competição<select value={config.league} onChange={e => change('league', e.target.value)}>
          <option value="">Todas</option>{inventory?.leagues.map(l => <option key={l}>{l}</option>)}
        </select></label>
        {[['min_odd', 'Odd mínima'], ['max_odd', 'Odd máxima'], ['stake', 'Stake fixa']].map(([key, label]) =>
          <label className="field" key={key}>{label}<input type="number" required step="any" value={config[key]}
            onChange={e => change(key, Number(e.target.value))} /></label>)}
        {[['start', 'De'], ['end', 'Até']].map(([key, label]) => <label className="field" key={key}>{label}
          <input type="date" value={config[key]} onChange={e => change(key, e.target.value)} /></label>)}
      </div>
      <button className="primary" disabled={busy || !inventory?.games}>{busy ? 'Calculando…' : 'Executar pré-jogo'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div role="status">
      <h3>Resultado pré-jogo</h3>
      <p>{result.count} operações · {result.wins} acertos · P/L {result.profit.toFixed(2)} · Yield {result.yield_pct ?? '—'}%</p>
      <p className="note">{result.limitations}</p>
      <Curve points={result.curve} />
      <details><summary>Últimas 100 operações</summary>
        <div className="table-wrap"><table><thead><tr><th>Data</th><th>Jogo</th><th>Placar</th><th>Odd</th><th>P/L</th></tr></thead>
          <tbody>{result.operations.map(o => <tr key={o.id}><td>{o.date}</td><td>{o.game}</td><td>{o.score}</td><td>{o.odd}</td><td>{o.profit}</td></tr>)}</tbody>
        </table></div>
      </details>
    </div>}
  </section>;
}

function Curve({ points }) {
  if (!points.length) return null;
  const values = [0, ...points.map(p => p.profit)];
  const low = Math.min(...values), high = Math.max(...values), span = high - low || 1;
  const max = points.at(-1).operation;
  const coords = ['0,110', ...points.map(p => `${p.operation / max * 600},${210 - (p.profit - low) / span * 200}`)];
  coords[0] = `0,${210 - (0 - low) / span * 200}`;
  return <svg viewBox="0 0 600 220" width="100%" role="img" aria-label="Curva de resultado acumulado">
    <polyline points={coords.join(' ')} fill="none" stroke="currentColor" strokeWidth="2" />
  </svg>;
}
