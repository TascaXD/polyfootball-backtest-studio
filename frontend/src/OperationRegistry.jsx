import React, { useState } from "react";

export default function OperationRegistry({ execute, api }) {
  const [page, setPage] = useState(null);
  const [revisions, setRevisions] = useState(false);
  async function load(offset = 0, all = revisions) {
    const data = await execute(() => api(`/operations?offset=${offset}&limit=100&revisions=${all}`));
    if (data) setPage(data);
  }
  return <section className="panel">
    <header className="panel-head"><h2>Registro de operações</h2>
      <button className="secondary" onClick={() => load()}>Consultar</button>
    </header>
    <label><input type="checkbox" checked={revisions} onChange={(e) => {
      setRevisions(e.target.checked);
      if (page) load(0, e.target.checked);
    }} /> Incluir revisões</label>
    {page && <>
      <p className="note">{page.total} registros disponíveis.</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Bot</th><th>Evento</th><th>Mercado</th><th>Entrada</th><th>Resultado</th><th>Revisão</th></tr></thead>
        <tbody>{page.items.map((op) => <tr key={`${op.id}-${op.revision}`}>
          <td>{op.bot_name || op.bot_id || "—"}</td><td>{op.event_name || "—"}</td>
          <td>{op.market_name || "—"}</td><td>{op.entry_time || "—"}</td>
          <td>{op.net_profit ?? "—"} {op.currency}</td><td>{op.revision}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="toolbar">
        <button className="secondary" disabled={!page.offset} onClick={() => load(Math.max(0, page.offset - page.limit))}>Anterior</button>
        <button className="secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Próxima</button>
      </div>
    </>}
  </section>;
}
