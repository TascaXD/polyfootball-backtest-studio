"""Registro local de operações importadas, com identidade e revisões auditáveis."""

import hashlib
import json
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from .realized import _decimal, _key, _read, import_history


def _text(value):
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value).strip() or None


def _number(value):
    number = _decimal(value)
    return str(number) if number is not None else None


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def parse_operations(payload: bytes, currency='UNKNOWN', source='layback', version=None):
    """Preserva campos ausentes e a origem. IDs compostos são aproximações explícitas."""
    import_history(payload, currency)  # Reuse size and format validation.
    rows = _read(payload)
    header = {_key(name): index for index, name in enumerate(rows[0])}
    operations = []
    for row in rows[1:]:
        if not any(value is not None and value != '' for value in row):
            continue

        def get(*names, row=row):
            for name in names:
                index = header.get(name)
                if index is not None and index < len(row) and row[index] is not None:
                    return row[index]
            return None

        stake = _decimal(get('firstbetliability', 'stake'))
        if stake is None or stake <= 0:
            stake = _decimal(get('stake'))
        profit = _decimal(get('netpl'))
        if stake is None or stake <= 0 or profit is None:
            continue
        operation = {
            'source': source, 'currency': currency,
            'source_id': _text(get('operationid', 'idoperacao', 'betid', 'idaposta')),
            'bot_id': _text(get('botid')), 'bot_name': _text(get('nomedobot', 'bot', 'strategy')),
            'version': version, 'event_id': _text(get('internaleventid', 'eventid')),
            'event_name': _text(get('nomedoevento', 'event')),
            'market_id': _text(get('iddomercado', 'marketid')),
            'market_name': _text(get('nomedomercado', 'market')),
            'entry_time': _text(get('datadaaposta', 'date')),
            'entry_minute': _number(get('minutodeentrada')),
            'exit_minute': _number(get('minutodesaida')),
            'stake': str(stake) if stake is not None else None,
            'net_profit': _number(get('netpl')), 'gross_profit': _number(get('pl')),
            'commission': _number(get('commission')),
            'status': _text(get('status')),
        }
        if operation['source_id']:
            identity = [source, operation['source_id']]
            operation['identity_quality'] = 'source_id'
        else:
            identity = [source, operation['bot_id'] or operation['bot_name'],
                        operation['event_id'] or operation['event_name'],
                        operation['market_id'] or operation['market_name'],
                        operation['entry_time'], operation['entry_minute']]
            operation['identity_quality'] = 'composite'
        operation['id'] = _digest(identity)
        operations.append(operation)
    return operations


def save_operations(database: str | Path, payload: bytes, currency='UNKNOWN',
                    source='layback', version=None):
    """Importação transacional. Reimportar conteúdo idêntico não cria revisão."""
    operations = parse_operations(payload, currency, source, version)
    seen = {}
    for operation in operations:
        fingerprint = _digest(operation)
        if operation['id'] in seen and seen[operation['id']] != fingerprint:
            raise ValueError('Identidade ambígua no arquivo; informe um ID único por operação')
        seen[operation['id']] = fingerprint
    result = {'inserted': 0, 'updated': 0, 'unchanged': 0}
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute('''CREATE TABLE IF NOT EXISTS operation_revisions (
            id TEXT NOT NULL, revision INTEGER NOT NULL, content TEXT NOT NULL,
            digest TEXT NOT NULL, recorded_at TEXT NOT NULL, PRIMARY KEY(id, revision))''')
        connection.execute('BEGIN IMMEDIATE')
        for operation in operations:
            digest = _digest(operation)
            previous = connection.execute(
                'SELECT revision, digest FROM operation_revisions WHERE id=? ORDER BY revision DESC LIMIT 1',
                (operation['id'],)).fetchone()
            if previous and previous[1] == digest:
                result['unchanged'] += 1
                continue
            revision = previous[0] + 1 if previous else 1
            connection.execute('INSERT INTO operation_revisions VALUES (?, ?, ?, ?, ?)',
                               (operation['id'], revision, json.dumps(operation, ensure_ascii=False),
                                digest, datetime.now(UTC).isoformat()))
            result['updated' if previous else 'inserted'] += 1
    return result


def load_operations(database: str | Path, revisions=False):
    """Retorna a revisão mais recente por operação ou todas as revisões."""
    if not Path(database).exists():
        return []
    with sqlite3.connect(database) as connection:
        query = 'SELECT content, revision, recorded_at FROM operation_revisions'
        if not revisions:
            query += ''' AS current WHERE revision = (SELECT MAX(other.revision)
                FROM operation_revisions AS other WHERE other.id = current.id)'''
        query += ' ORDER BY id, revision'
        return [{**json.loads(content), 'revision': revision, 'recorded_at': recorded_at}
                for content, revision, recorded_at in connection.execute(query)]
