"""Versioned research presets, including recovered legacy formula."""

from backend.app.simulator import Strategy

LEGACY_FORMULA = (
    '((sot_a-sot_h)*5+(cross_a-cross_h)*2+(corners_a-corners_h)*3+'
    '(poss_a-poss_h)*0.1-90/(minute-1))/10-(100/prelive_odd_home)*0.02-xg_h'
)


def presets():
    common = {'market': 'MATCH_ODDS_HOME', 'side': 'LAY', 'min_minute': 45,
              'max_minute': 70, 'min_odd': 1.01, 'max_odd': 2.2}
    results = [
        {'id': 'over-ht', 'status': 'pilot', 'config': Strategy().model_dump()},
        {'id': 'over-ft', 'status': 'pilot', 'config': Strategy(name='Over 1.5 FT · controle',
          market='OVER_1_5_FT', min_minute=45, max_minute=70).model_dump()},
    ]
    for score in ('0-0', '1-1', '2-2'):
        results.append({'id': f'lay-casa-{score}', 'status': 'control_without_indicator',
                        'config': Strategy(name=f'LAY CASA · controle {score}', score=score, **common).model_dump()})
    results.append({'id': 'lay-casa-original', 'status': 'missing_live_statistics',
                    'note': 'Fórmula recuperada do dossiê; cruzamentos certos, posse, xG e odd pré-live '
                            'histórica não estão disponíveis na amostra atual. Stake e liquidez originais desconhecidas.',
                    'config': Strategy(name='LAY CASA · fórmula original', score='0-0,1-1,2-2',
                                       indicators={'lay_casa': LEGACY_FORMULA},
                                       rules=[{'field': 'lay_casa', 'op': '>=', 'value': -1.69}],
                                       **common).model_dump()})
    return results
