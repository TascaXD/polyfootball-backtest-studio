"""Catálogo e conciliação local de fontes. Não realiza chamadas de rede."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path

from backend.app.match_linking import normalize_team

SOURCES = {
    'openfootball': {'format': 'openfootball', 'access': 'arquivo local', 'license': 'CC0 declarada',
                     'url': 'https://github.com/openfootball/football.json'},
    'statsbomb': {'format': 'statsbomb', 'access': 'arquivo local', 'license': 'uso restrito pelos termos',
                  'url': 'https://github.com/hudl/open-data'},
    'football_data_uk': {'format': 'football_data', 'access': 'download manual permitido para uso pessoal',
                         'license': 'restrições de uso e frequência',
                         'url': 'https://football-data.co.uk/contact.php'},
    'wyscout_open': {'format': 'wyscout', 'access': 'arquivos locais de partidas e equipes', 'license': 'verificar licença do item',
                     'url': 'https://doi.org/10.6084/m9.figshare.c.4415000.v5'},
    'normalized_local': {'format': 'normalized', 'access': 'arquivo local com autorização',
                         'license': 'conforme origem declarada pelo usuário',
                         'url': None},
    'api_football': {'format': None, 'access': 'desativada, cota e chave', 'license': 'conforme plano',
                     'url': 'https://www.api-football.com/pricing'},
    'football_data_org': {'format': None, 'access': 'desativada, cota e chave', 'license': 'conforme plano',
                          'url': 'https://www.football-data.org/coverage'},
    'sportmonks': {'format': None, 'access': 'desativada, cota e chave', 'license': 'conforme plano',
                   'url': 'https://www.sportmonks.com/football-api/free-plan/'},
    'thesportsdb': {'format': None, 'access': 'desativada, limite de acesso', 'license': 'conforme termos',
                    'url': 'https://www.thesportsdb.com/API.php'},
    'openligadb': {'format': None, 'access': 'desativada, frequência limitada', 'license': 'ODbL, verificar obrigações',
                   'url': 'https://www.openligadb.de/en/terms-of-use'},
}


@dataclass(frozen=True)
class Fixture:
    external_id: str
    day: str
    home: str
    away: str
    home_score: int | None
    away_score: int | None
    score_kind: str
    metrics: dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        date.fromisoformat(self.day)
        if not self.external_id or not self.home.strip() or not self.away.strip():
            raise ValueError('Identidade de partida incompleta')
        if normalize_team(self.home) == normalize_team(self.away):
            raise ValueError('Equipes iguais')
        if (self.home_score is None) != (self.away_score is None):
            raise ValueError('Placar incompleto')
        if self.home_score is not None and any(type(x) is not int or x < 0
                                               for x in (self.home_score, self.away_score)):
            raise ValueError('Placar inválido')
        if self.score_kind not in ('regulation', 'reported'):
            raise ValueError('Tipo de placar inválido')
        if any(not isinstance(k, str) or not k or type(v) not in (int, float)
               or not isfinite(v) or v < 0 for k, v in self.metrics.items()):
            raise ValueError('Métricas inválidas')


def parse_json(raw, fmt, teams=None):
    data = json.loads(raw.decode('utf-8-sig'))
    if fmt == 'openfootball':
        records = []
        for row in data['matches']:
            ft = (row.get('score') or {}).get('ft') or [None, None]
            if len(ft) != 2:
                raise ValueError('Placar OpenFootball inválido')
            # O formato não garante ID. Alterações de data exigem revisão do vínculo.
            key = json.dumps([row['date'], row['team1'], row['team2']], ensure_ascii=False)
            records.append(Fixture(hashlib.sha256(key.encode()).hexdigest(), row['date'],
                                   row['team1'], row['team2'], *ft, 'regulation'))
        return records
    if fmt == 'statsbomb':
        scopes = {(r['competition']['competition_id'], r['season']['season_id']) for r in data}
        if len(scopes) > 1:
            raise ValueError('Separe competições e temporadas StatsBomb')
        return [Fixture(str(r['match_id']), r['match_date'], r['home_team']['home_team_name'],
                        r['away_team']['away_team_name'], r.get('home_score'), r.get('away_score'),
                        'reported') for r in data]
    if fmt == 'normalized':
        return [Fixture(**row) for row in data]
    if fmt == 'wyscout':
        if teams is None:
            raise ValueError('Wyscout exige o arquivo local de equipes')
        if len({(r.get('competitionId'), r.get('seasonId')) for r in data}) > 1:
            raise ValueError('Separe competições e temporadas Wyscout')
        names = {str(t['wyId']): t['name'] for t in teams}
        if len(names) != len(teams):
            raise ValueError('IDs de equipes Wyscout duplicados')
        records = []
        for row in data:
            sides = {t['side']: t for t in row['teamsData'].values()}
            if set(sides) != {'home', 'away'} or len(row['teamsData']) != 2:
                raise ValueError('Mando Wyscout inválido')
            home, away = sides['home'], sides['away']
            scores = (home.get('score'), away.get('score'))
            if any(s is None or s < 0 for s in scores):
                scores = (None, None)
            records.append(Fixture(str(row['wyId']), date.fromisoformat(row['dateutc'][:10]).isoformat(),
                                   names[str(home['teamId'])], names[str(away['teamId'])],
                                   *scores, 'reported'))
        return records
    raise ValueError('Formato JSON não suportado')


def parse_football_data(raw, season=None):
    import csv
    import io

    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252')
    reader = csv.DictReader(io.StringIO(text))
    european = {'Date', 'HomeTeam', 'AwayTeam', 'FTHG', 'FTAG'}.issubset(reader.fieldnames or ())
    brazilian = {'Date', 'Home', 'Away', 'HG', 'AG'}.issubset(reader.fieldnames or ())
    if not european and not brazilian:
        raise ValueError('Colunas Football-Data não reconhecidas')
    rows = list(reader)
    seasons = {r['Season'].strip() for r in rows if r.get('Season', '').strip()}
    if seasons and season is None and len(seasons) > 1:
        raise ValueError('Informe a temporada para arquivos com várias temporadas')
    if seasons and season is not None and season not in seasons:
        raise ValueError('Temporada ausente no arquivo')
    if season is not None and seasons:
        rows = [r for r in rows if r.get('Season', '').strip() == season]
    leagues = {(r.get('Country', '').strip(), r.get('League', '').strip(), r.get('Div', '').strip())
               for r in rows if r.get('Date')}
    if len(leagues) > 1:
        raise ValueError('Arquivo contém mais de uma competição')
    result = []
    for row in rows:
        if not row.get('Date'):
            continue
        for fmt in ('%d/%m/%Y', '%d/%m/%y', '%Y-%m-%d'):
            try:
                day = datetime.strptime(row['Date'], fmt).date().isoformat()
                break
            except ValueError:
                continue
        else:
            raise ValueError('Data Football-Data inválida')
        home, away = (row['HomeTeam'], row['AwayTeam']) if european else (row['Home'], row['Away'])
        scores = [int(row[k]) if row[k] else None for k in (('FTHG', 'FTAG') if european else ('HG', 'AG'))]
        metrics = {}
        if european:
            for column, metric in {'HS': 'shots_home', 'AS': 'shots_away', 'HST': 'sot_home',
                                   'AST': 'sot_away', 'HC': 'corners_home', 'AC': 'corners_away',
                                   'HY': 'yellow_home', 'AY': 'yellow_away',
                                   'HR': 'red_home', 'AR': 'red_away'}.items():
                if (row.get(column) or '').strip():
                    metrics[metric] = int(row[column])
        key = json.dumps([day, home, away], ensure_ascii=False)
        result.append(Fixture(hashlib.sha256(key.encode()).hexdigest(), day, home, away,
                              *scores, 'regulation', metrics))
    return result


def read_source(path, source, season=None, teams_path=None):
    if source not in SOURCES or not SOURCES[source]['format']:
        raise ValueError('Fonte sem importador local habilitado')
    raw = Path(path).read_bytes()
    fmt = SOURCES[source]['format']
    if teams_path and fmt != 'wyscout':
        raise ValueError('--teams é exclusivo do Wyscout')
    teams = json.loads(Path(teams_path).read_text(encoding='utf-8-sig')) if teams_path else None
    rows = parse_football_data(raw, season) if fmt == 'football_data' else parse_json(raw, fmt, teams)
    if len({r.external_id for r in rows}) != len(rows):
        raise ValueError('IDs externos duplicados no arquivo')
    checksum = hashlib.sha256(raw)
    if teams_path:
        checksum.update(b'\0teams\0' + Path(teams_path).read_bytes())
    return rows, checksum.hexdigest()


SCHEMA = '''
CREATE TABLE IF NOT EXISTS batches(source TEXT, competition TEXT, season TEXT, sha256 TEXT,
    imported_at TEXT, PRIMARY KEY(source, competition, season, sha256));
CREATE TABLE IF NOT EXISTS fixtures(id INTEGER PRIMARY KEY, competition TEXT, season TEXT,
    day TEXT, home TEXT, away TEXT);
CREATE INDEX IF NOT EXISTS fixture_lookup ON fixtures(competition,season,day,home,away);
CREATE TABLE IF NOT EXISTS links(source TEXT, competition TEXT, season TEXT, external_id TEXT,
    fixture_id INTEGER REFERENCES fixtures(id), PRIMARY KEY(source,competition,season,external_id));
CREATE TABLE IF NOT EXISTS observations(source TEXT, competition TEXT, season TEXT, sha256 TEXT,
    external_id TEXT, fixture_id INTEGER REFERENCES fixtures(id), payload TEXT, status TEXT,
    PRIMARY KEY(source,competition,season,sha256,external_id));
'''


def import_rows(database, source, competition, season, rows, checksum, aliases=None):
    """Vincula somente data, competição, temporada e mando exatos após aliases explícitos."""
    if source not in SOURCES or not SOURCES[source]['format'] or not competition or not season:
        raise ValueError('Fonte, competição e temporada são obrigatórias')
    if len({r.external_id for r in rows}) != len(rows):
        raise ValueError('IDs externos duplicados')
    aliases = {normalize_team(k): normalize_team(v) for k, v in (aliases or {}).items()}

    def canonical(name):
        name = normalize_team(name)
        return aliases.get(name, name)

    counts = {'linked': 0, 'created': 0, 'ambiguous': 0, 'conflict': 0, 'unchanged': 0}
    with (database if isinstance(database, sqlite3.Connection) else sqlite3.connect(database)) as con:
        con.execute('PRAGMA foreign_keys=ON')
        con.executescript(SCHEMA)
        con.execute('BEGIN IMMEDIATE')
        scope = (source, competition, season)
        if con.execute('SELECT 1 FROM batches WHERE source=? AND competition=? AND season=? AND sha256=?',
                       (*scope, checksum)).fetchone():
            counts['unchanged'] = len(rows)
            return counts
        for row in rows:
            home, away = canonical(row.home), canonical(row.away)
            known = con.execute('SELECT fixture_id FROM links WHERE source=? AND competition=? AND season=? '
                                'AND external_id=?', (*scope, row.external_id)).fetchone()
            candidates = con.execute('SELECT id FROM fixtures WHERE competition=? AND season=? AND day=? '
                                     'AND home=? AND away=?', (competition, season, row.day, home, away)).fetchall()
            occupied = (con.execute('SELECT external_id FROM links WHERE source=? AND competition=? '
                                    'AND season=? AND fixture_id=?', (*scope, candidates[0][0])).fetchone()
                        if len(candidates) == 1 else None)
            fixture_id = None
            if occupied and occupied[0] != row.external_id or known and (len(candidates) != 1 or candidates[0][0] != known[0]):
                status = 'conflict'
            elif len(candidates) > 1:
                status = 'ambiguous'
            elif candidates:
                fixture_id = candidates[0][0]
                status = 'linked'
            else:
                cursor = con.execute('INSERT INTO fixtures(competition,season,day,home,away) VALUES(?,?,?,?,?)',
                                     (competition, season, row.day, home, away))
                fixture_id = cursor.lastrowid
                status = 'created'
            if fixture_id is not None:
                con.execute('INSERT OR IGNORE INTO links VALUES(?,?,?,?,?)', (*scope, row.external_id, fixture_id))
            con.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?)',
                        (*scope, checksum, row.external_id, fixture_id,
                         json.dumps(asdict(row), ensure_ascii=False), status))
            counts[status] += 1
        con.execute('INSERT INTO batches VALUES(?,?,?,?,?)', (*scope, checksum, datetime.now(UTC).isoformat()))
    return counts


def quality(database, fixture_id=None):
    """Resumo por partida, sem misturar placares de tipos diferentes ou revisões conflitantes."""
    if not Path(database).is_file():
        return []
    with sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True) as con:
        query = 'SELECT fixture_id,source,payload FROM observations WHERE fixture_id IS NOT NULL'
        rows = con.execute(query + (' AND fixture_id=?' if fixture_id is not None else ''),
                           (fixture_id,) if fixture_id is not None else ()).fetchall()
    groups = {}
    for row_fixture_id, source, payload in rows:
        row = json.loads(payload)
        group = groups.setdefault(row_fixture_id, {})
        if row['home_score'] is not None:
            group.setdefault(row['score_kind'], {}).setdefault(source, set()).add(
                (row['home_score'], row['away_score']))
        for field_name, value in row.get('metrics', {}).items():
            group.setdefault(f'metric:{field_name}', {}).setdefault(source, set()).add(value)
    result = []
    for row_fixture_id, kinds in sorted(groups.items()):
        for kind, sources in sorted(kinds.items()):
            values = set().union(*sources.values())
            result.append({'fixture_id': row_fixture_id, 'score_kind': kind, 'sources': sorted(sources),
                           'values': {source: sorted(values) for source, values in sources.items()},
                           'status': 'divergent' if len(values) > 1 else 'corroborated'
                           if len(sources) > 1 else 'single_source'})
    return result


def list_fixtures(database, competition=None, season=None, offset=0, limit=25):
    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError('Paginação inválida')
    if not Path(database).is_file():
        return []
    with sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True) as con:
        con.row_factory = sqlite3.Row
        return [dict(row) for row in con.execute('''SELECT id,competition,season,day,home,away FROM fixtures
            WHERE (? IS NULL OR competition=?) AND (? IS NULL OR season=?)
            ORDER BY day DESC,id DESC LIMIT ? OFFSET ?''',
            (competition, competition, season, season, limit, offset))]


def fixture_detail(database, fixture_id):
    if not Path(database).is_file():
        return None
    with sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True) as con:
        con.row_factory = sqlite3.Row
        fixture = con.execute('SELECT * FROM fixtures WHERE id=?', (fixture_id,)).fetchone()
        if fixture is None:
            return None
        observations = [dict(row) for row in con.execute('''SELECT o.source,o.sha256,o.status,o.payload,
            b.imported_at FROM observations o JOIN batches b ON o.source=b.source
            AND o.competition=b.competition AND o.season=b.season AND o.sha256=b.sha256
            WHERE o.fixture_id=? ORDER BY b.imported_at DESC''', (fixture_id,))]
    for row in observations:
        row['payload'] = json.loads(row['payload'])
    return {'fixture': dict(fixture), 'observations': observations, 'quality': quality(database, fixture_id)}


def registry_summary(database):
    if not Path(database).is_file():
        return {'sources': [], 'fixtures': 0, 'field_status': {}, 'unresolved': 0}
    with sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True) as con:
        sources = [{'source': source, 'observations': count} for source, count in con.execute(
            'SELECT source,count(*) FROM observations GROUP BY source ORDER BY source')]
        fixtures = con.execute('SELECT count(*) FROM fixtures').fetchone()[0]
        unresolved = con.execute('SELECT count(*) FROM observations WHERE fixture_id IS NULL').fetchone()[0]
    statuses = {}
    for row in quality(database):
        statuses[row['status']] = statuses.get(row['status'], 0) + 1
    return {'sources': sources, 'fixtures': fixtures, 'field_status': statuses, 'unresolved': unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path('data/source_registry.sqlite'))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('catalog')
    sub.add_parser('summary')
    qual = sub.add_parser('quality')
    qual.add_argument('--fixture', type=int)
    imp = sub.add_parser('import')
    imp.add_argument('source', choices=sorted(SOURCES))
    imp.add_argument('competition', help='ID canônico escolhido para todas as fontes')
    imp.add_argument('season', help='Temporada canônica')
    imp.add_argument('file', type=Path)
    imp.add_argument('--aliases', type=Path, help='JSON de nome alternativo para nome canônico')
    imp.add_argument('--teams', type=Path, help='JSON local de equipes para Wyscout')
    imp.add_argument('--write', action='store_true', help='Grava no banco. Sem esta opção, apenas valida.')
    args = parser.parse_args()
    if args.command == 'catalog':
        value = SOURCES
    elif args.command == 'summary':
        value = registry_summary(args.db)
    elif args.command == 'quality':
        value = quality(args.db, args.fixture)
    else:
        rows, checksum = read_source(args.file, args.source, args.season, args.teams)
        aliases = json.loads(args.aliases.read_text(encoding='utf-8')) if args.aliases else None
        if args.write:
            args.db.parent.mkdir(parents=True, exist_ok=True)
            value = import_rows(args.db, args.source, args.competition, args.season, rows, checksum, aliases)
        else:
            with closing(sqlite3.connect(':memory:')) as preview:
                if args.db.is_file():
                    with closing(sqlite3.connect(f'{args.db.resolve().as_uri()}?mode=ro', uri=True)) as original:
                        original.backup(preview)
                counts = import_rows(preview, args.source, args.competition, args.season, rows, checksum, aliases)
            value = {'preview': True, 'records': len(rows), 'sha256': checksum, 'reconciliation': counts}
    print(json.dumps(value, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
