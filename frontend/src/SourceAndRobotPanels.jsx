import React, { useEffect, useState } from 'react';

const labels = {
  supported: 'Documentado', unsupported: 'Fora do perfil', unknown: 'Não verificado',
  simulation: 'Premissa da simulação', unverified: 'Não verificado', documented: 'Documentado',
};

export function RobotCheck({ config, api }) {
  const [profiles, setProfiles] = useState({});
  const [selected, setSelected] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    api('/robot-profiles').then(p => { if (active) setProfiles(p); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [api]);
  useEffect(() => { setResult(null); }, [config, selected]);
  async function check() {
    setBusy(true); setError('');
    try {
      const value = await api('/robot-check', { strategy: config, profile_id: selected || null });
      setResult({ value, config, selected });
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  const current = result?.config === config && result?.selected === selected ? result.value : null;
  return <details className="form-section">
    <summary>Compatibilidade com o robô</summary>
    <p className="note">Compare as regras com um perfil documentado da plataforma. O simulador não comprova suporte externo.</p>
    <label>Perfil da plataforma{' '}
      <select value={selected} onChange={e => setSelected(e.target.value)}>
        <option value="">Sem perfil verificado</option>
        {Object.entries(profiles).map(([id, p]) => <option key={id} value={id}>{p.name}</option>)}
      </select>
    </label>
    {selected && <p className="note">Evidência: {profiles[selected]?.evidence} · {profiles[selected]?.checked_on}</p>}
    <button type="button" className="small-btn" disabled={busy} onClick={check}>Verificar configuração</button>
    {error && <p role="alert">{error}</p>}
    {current && <div className="note" role="status">
      <strong>{labels[current.status] || current.status}</strong>
      {current.items.map(item => <p key={item.item}>{item.item} · {labels[item.status]} · {item.detail}</p>)}
      <p>{current.scope}</p>
    </div>}
  </details>;
}

export function SourceRegistryPanel({ api }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    api('/source-registry').then(v => { if (active) setData(v); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [api]);
  return <details className="form-section">
    <summary>Catálogo de fontes locais</summary>
    <MarketEvidencePanel api={api} />
    {error && <p role="alert">{error}</p>}
    {data && <>
      <p className="note">{data.summary.fixtures} partidas conciliadas · {data.summary.unresolved} observações pendentes.</p>
      <p className="note">Comparações por campo · {Object.entries(data.summary.field_status).map(([k,v]) => `${k}: ${v}`).join(' · ') || 'sem dados'}</p>
      {Object.entries(data.catalog).map(([id, source]) => <p className="note" key={id}>
        {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{id}</a> : id} · {source.access} · {source.license}
      </p>)}
      <FixtureBrowser api={api} />
      <p className="note">Importação local pelo comando descrito em README. A concordância não mede independência.</p>
    </>}
  </details>;
}

function MarketEvidencePanel({ api }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  async function refresh() {
    try { setData(await api('/market-evidence')); setError(''); }
    catch (e) { setError(e.message); }
  }
  useEffect(() => { refresh(); }, [api]);
  return <div className="note">
    <strong>Evidências de mercado</strong>
    {error && <p role="alert">{error}</p>}
    {data && <>
      <p>{data.records} registros · {data.assets} identificadores</p>
      {Object.entries(data.kinds).map(([kind, count]) => <p key={kind}>{kind} · {count}</p>)}
      <p>Preços e negócios não comprovam execução. O arquivo de evidências é separado do simulador.</p>
    </>}
    <button type="button" className="small-btn" onClick={refresh}>Atualizar evidências</button>
  </div>;
}

function FixtureBrowser({ api }) {
  const [rows, setRows] = useState(null);
  const [offset, setOffset] = useState(0);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function page(next) {
    setBusy(true); setError(''); setDetail(null);
    try {
      const value = await api(`/source-registry/fixtures?offset=${next}&limit=25`);
      setRows(value); setOffset(next);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function inspect(id) {
    setBusy(true); setError(''); setDetail(null);
    try { setDetail(await api(`/source-registry/fixtures/${id}`)); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <div className="source-info">
    <button type="button" className="small-btn" disabled={busy} onClick={() => page(0)}>Consultar partidas</button>
    {error && <p role="alert">{error}</p>}
    {rows && <>
      {rows.length === 0 && <p>Sem partidas nesta página.</p>}
      {rows.map(row => <div key={row.id}>
        <button type="button" className="plain" disabled={busy} onClick={() => inspect(row.id)}>
          {row.day} · {row.home} × {row.away} · {row.competition} {row.season}
        </button>
      </div>)}
      <button type="button" className="small-btn" disabled={busy || offset === 0} onClick={() => page(offset - 25)}>Anterior</button>{' '}
      <button type="button" className="small-btn" disabled={busy || rows.length < 25} onClick={() => page(offset + 25)}>Próxima</button>
    </>}
    {detail && <div className="note" role="status">
      <strong>Origens · {[...new Set(detail.observations.map(o => o.source))].join(', ')}</strong>
      {detail.quality.map(item => <p key={item.score_kind}>{item.score_kind} · {item.status} ·{' '}
        {Object.entries(item.values).map(([source, values]) => `${source}: ${JSON.stringify(values)}`).join(' · ')}
      </p>)}
      {detail.observations.map(o => <p key={`${o.source}-${o.sha256}`}>{o.source} · {o.imported_at} · {o.sha256.slice(0, 12)}</p>)}
    </div>}
  </div>;
}
