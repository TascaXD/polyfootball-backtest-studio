from backend.app.reports import _field
from backend.app.stability import stability_report


def test_stability_preserves_simultaneous_settlements():
    operations = [
        {'exit_at': '2026-01-01T10:00:00+00:00', 'profit': value, 'stake': 5}
        for value in (3, -5)
    ]
    result = stability_report(operations, window=1, minimum=2)
    assert result['total']['profit'] == -2
    assert sum(b['count'] > 0 for b in result['blocks']) == 1
    assert result['recent']['count'] == 2


def test_brt_calendar_uses_local_date():
    operation = {'entry_at': '2026-01-02T01:30:00+00:00'}
    assert _field(operation, 'entry_day_brt') == '2026-01-01'
    assert _field(operation, 'entry_hour_brt') == '22h'
    assert _field(operation, 'entry_weekday_brt') == 'Quinta'
