"""Conciliação conservadora de partidas por nomes e horário com fuso."""

import unicodedata
from datetime import timedelta

from backend.app.temporal_stats import utc_time


def normalize_team(name):
    text = unicodedata.normalize('NFKD', name.casefold())
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def link_match(home, away, kickoff, candidates, aliases=None, tolerance_minutes=60):
    """Retorna candidatos únicos ou ambiguidade explícita. Preserva mando."""
    if tolerance_minutes < 0:
        raise ValueError('Tolerância inválida')
    aliases = {normalize_team(k): normalize_team(v) for k, v in (aliases or {}).items()}

    def name(value):
        normalized = normalize_team(value)
        return aliases.get(normalized, normalized)

    time = utc_time(kickoff)
    matches = []
    for candidate in candidates:
        if name(candidate['home']) != name(home) or name(candidate['away']) != name(away):
            continue
        if abs(utc_time(candidate['kickoff']) - time) <= timedelta(minutes=tolerance_minutes):
            matches.append(candidate['id'])
    return {'status': 'matched' if len(matches) == 1 else 'ambiguous' if matches else 'unmatched',
            'match_id': matches[0] if len(matches) == 1 else None, 'candidates': matches}
