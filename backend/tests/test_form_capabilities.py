from backend.app.form_capabilities import get_form_capabilities
from backend.app.simulator import Strategy


def test_catalog_covers_entire_strategy_schema_and_has_unique_fields():
    catalog = get_form_capabilities()
    categories = catalog['categories']
    assert catalog['platform'] == 'polymarket'
    assert {category['id'] for category in categories} == {
        'entry', 'management', 'score', 'statistics', 'history', 'teams', 'exit', 'settings',
    }
    fields = [field for category in categories for field in category['fields']]
    assert len({field['id'] for field in fields}) == len(fields)
    assert {key for field in fields for key in field['config_keys']} == set(Strategy.model_fields)
    assert all(field['label'] and field['detail'] for field in fields)


def test_catalog_identifies_simulated_execution_and_absent_layback_fields():
    fields = {field['id']: field for category in get_form_capabilities()['categories']
              for field in category['fields']}
    assert {field['status'] for field in fields.values()} == {'supported', 'partial', 'unavailable'}
    assert all(not field['config_keys'] for field in fields.values() if field['status'] == 'unavailable')
    for identifier in ('platform', 'market', 'side', 'liquidity', 'order_type',
                       'statistics_provider', 'exit_stops'):
        assert fields[identifier]['status'] == 'partial'
    for identifier in ('gap', 'ticks', 'previous_matches', 'prelive', 'freebet', 'exit_rules'):
        assert fields[identifier]['status'] == 'unavailable'
    assert fields['score']['status'] == 'supported'
    assert fields['initial_bank']['status'] == 'supported'
    assert fields['test_dates']['status'] == 'supported'
