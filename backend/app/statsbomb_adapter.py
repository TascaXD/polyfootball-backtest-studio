"""Reconstrução exploratória de contagens a partir de eventos StatsBomb locais."""

import argparse
import json
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import TextIO

from backend.app.temporal_stats import Snapshot, utc_time

PROVIDER = 'statsbomb_reconstructed_v1'


def reconstruct(events, *, match_id, provider_match_id, home_id, away_id, period_starts,
                delay_seconds, ingested_at):
    """Exige horários reais dos períodos e atraso assumido pelo pesquisador.

    Os horários de disponibilidade são modelados. Posse e odd pré-jogo não
    são inferidas dos eventos. Contagens representam eventos classificados
    pela StatsBomb e podem diferir das de outros fornecedores.
    """
    if not match_id or not provider_match_id or home_id == away_id or delay_seconds < 0:
        raise ValueError('Identidade ou atraso inválido')
    starts = {int(key): utc_time(value) for key, value in period_starts.items()}
    if set(starts) != {1, 2} or starts[2] <= starts[1]:
        raise ValueError('Informe os inícios dos dois períodos em UTC com fuso')
    ingested = utc_time(ingested_at)
    timeline = []
    seen = set()
    for event in events:
        period = event.get('period')
        if period not in starts:
            continue
        event_id = event.get('id')
        if not event_id or event_id in seen:
            raise ValueError('Evento sem ID ou duplicado')
        seen.add(event_id)
        clock = time.fromisoformat(event['timestamp'])
        elapsed = timedelta(hours=clock.hour, minutes=clock.minute, seconds=clock.second,
                            microseconds=clock.microsecond)
        duration = float(event.get('duration') or 0)
        if duration < 0:
            raise ValueError('Duração inválida')
        completed = starts[period] + elapsed + timedelta(seconds=duration)
        if period == 1 and completed >= starts[2]:
            raise ValueError('Evento do primeiro período invade o segundo')
        timeline.append((completed, event.get('index', 0), event))
    if not timeline:
        return []
    timeline.sort(key=lambda item: (item[0], item[1]))
    counts = {f'{metric}_{side}': 0.0 for metric in ('sot', 'cross', 'corners', 'xg')
              for side in ('h', 'a')}
    sides = {home_id: 'h', away_id: 'a'}
    xg_valid = {'h': True, 'a': True}
    for _, _, event in timeline:
        side = sides.get(event.get('team', {}).get('id'))
        if side and event.get('type', {}).get('name') == 'Shot' and event.get('shot', {}).get('statsbomb_xg') is None:
            xg_valid[side] = False
    buckets = defaultdict(list)
    for completed, _, event in timeline:
        # O próximo minuto completo impede usar eventos ainda não concluídos.
        start = starts[event['period']]
        minute = int((completed - start).total_seconds() // 60) + 1
        boundary = start + timedelta(minutes=minute)
        if event['period'] == 1 and boundary >= starts[2]:
            boundary = completed
        buckets[boundary].append(event)
    result = []
    for boundary, batch in sorted(buckets.items()):
        for event in batch:
            side = sides.get(event.get('team', {}).get('id'))
            if side is None:
                continue
            kind = event.get('type', {}).get('name')
            if kind == 'Shot':
                shot = event.get('shot', {})
                if shot.get('outcome', {}).get('name') in {'Goal', 'Saved'}:
                    counts[f'sot_{side}'] += 1
                if xg_valid[side]:
                    counts[f'xg_{side}'] += float(shot['statsbomb_xg'])
            elif kind == 'Pass':
                passing = event.get('pass', {})
                if passing.get('type', {}).get('name') == 'Corner':
                    counts[f'corners_{side}'] += 1
                if passing.get('cross') and not passing.get('outcome'):
                    counts[f'cross_{side}'] += 1
        available = boundary + timedelta(seconds=delay_seconds)
        if available > ingested:
            raise ValueError('Disponibilidade modelada posterior à importação')
        for field, value in counts.items():
            if field.startswith('xg_') and not xg_valid[field[-1]]:
                continue
            result.append(Snapshot(str(match_id), PROVIDER, str(provider_match_id), field, value,
                                   boundary, boundary, available, ingested))
    return result


def write_jsonl(snapshots, output: TextIO):
    output.writelines(json.dumps(item.__dict__, default=lambda value: value.isoformat()) + '\n'
                      for item in snapshots)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events', type=Path)
    parser.add_argument('mapping', type=Path, help='JSON com IDs e inícios reais dos períodos')
    parser.add_argument('--output', type=Path, help='Novo JSONL; sem opção, imprime prévia')
    args = parser.parse_args()
    mapping = json.loads(args.mapping.read_text(encoding='utf-8'))
    events = json.loads(args.events.read_text(encoding='utf-8'))
    from datetime import UTC

    snapshots = reconstruct(events, **mapping, ingested_at=datetime.now(UTC))
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            write_jsonl(snapshots, output)
    else:
        import sys

        write_jsonl(snapshots, sys.stdout)


if __name__ == '__main__':
    main()
