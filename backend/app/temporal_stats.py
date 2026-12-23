"""Snapshots históricos com disponibilidade explícita para consultas causais."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite


def utc_time(value):
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None:
        raise ValueError('Timestamp precisa de fuso horário')
    return parsed.astimezone(UTC)


@dataclass(frozen=True)
class Snapshot:
    match_id: str
    provider: str
    provider_match_id: str
    field: str
    value: float
    event_at: datetime
    observed_at: datetime
    available_at: datetime
    ingested_at: datetime
    revision: int = 1

    def __post_init__(self):
        for name in ('event_at', 'observed_at', 'available_at', 'ingested_at'):
            object.__setattr__(self, name, utc_time(getattr(self, name)))
        if not isfinite(self.value) or self.revision < 1:
            raise ValueError('Valor ou revisão inválidos')
        if not self.event_at <= self.observed_at <= self.available_at <= self.ingested_at:
            raise ValueError('Ordem temporal inválida')


def as_of(snapshots, match_id, provider, decision_at, max_age_minutes=3):
    """Consulta apenas observações disponíveis na decisão, com origem explícita."""
    if max_age_minutes < 0:
        raise ValueError('Idade máxima inválida')
    decision = utc_time(decision_at)
    latest = {}
    for item in snapshots:
        if item.match_id != match_id or item.provider != provider:
            continue
        if item.available_at > decision or item.observed_at > decision:
            continue
        if decision - item.observed_at > timedelta(minutes=max_age_minutes):
            continue
        previous = latest.get(item.field)
        if previous is None or (item.observed_at, item.available_at, item.revision) > (
            previous.observed_at, previous.available_at, previous.revision
        ):
            latest[item.field] = item
    return latest


def save_snapshots(database, snapshots):
    """Persiste revisões imutáveis em banco separado, com transação."""
    with sqlite3.connect(database) as connection:
        connection.execute('''CREATE TABLE IF NOT EXISTS snapshots (
            match_id TEXT, provider TEXT, provider_match_id TEXT, field TEXT, value REAL,
            event_at TEXT, observed_at TEXT, available_at TEXT, ingested_at TEXT,
            revision INTEGER, PRIMARY KEY(match_id, provider, field, observed_at, revision))''')
        for item in snapshots:
            values = (item.match_id, item.provider, item.provider_match_id, item.field, item.value,
                      item.event_at.isoformat(), item.observed_at.isoformat(),
                      item.available_at.isoformat(), item.ingested_at.isoformat(), item.revision)
            previous = connection.execute('''SELECT * FROM snapshots WHERE match_id=? AND provider=?
                AND field=? AND observed_at=? AND revision=?''',
                (item.match_id, item.provider, item.field, item.observed_at.isoformat(), item.revision)).fetchone()
            # Uma nova importação pode ter outro ingested_at. Preserve a primeira
            # ingestão e rejeite alterações no conteúdo da mesma revisão.
            if previous and (previous[:8], previous[9:]) != (values[:8], values[9:]):
                raise ValueError('Revisão conflitante de snapshot')
            if not previous:
                connection.execute('INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', values)


def load_snapshots(database):
    from pathlib import Path

    if not Path(database).is_file():
        return ()
    with sqlite3.connect(database) as connection:
        return tuple(Snapshot(*row) for row in connection.execute('SELECT * FROM snapshots'))
