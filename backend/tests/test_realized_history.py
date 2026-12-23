import pytest

from backend.app.realized_history import load_operations, parse_operations, save_operations


def report(profit, bot='Bot A'):
    return (f'Bot ID;Nome do Bot;ID do Mercado;internalEventId;Data da Aposta;'
            f'stake;netPl;PL;commission\n1;{bot};2;3;2025-01-02;10;{profit};2;0.1\n').encode()


def test_reimport_and_revision(tmp_path):
    database = tmp_path / 'history.sqlite'
    assert save_operations(database, report('1.9'))['inserted'] == 1
    assert save_operations(database, report('1.9'))['unchanged'] == 1
    assert save_operations(database, report('2.9'))['updated'] == 1
    assert len(load_operations(database)) == 1
    assert len(load_operations(database, revisions=True)) == 2
    assert load_operations(database)[0]['net_profit'] == '2.9'


def test_ambiguous_batch_rejected(tmp_path):
    payload = report('1.9') + b'1;Bot A;2;3;2025-01-02;10;3;2;0.1\n'
    with pytest.raises(ValueError, match='ambígua'):
        save_operations(tmp_path / 'history.sqlite', payload)


def test_invalid_rows_and_liability_fallback():
    payload = (b'bot;stake;firstBetLiability;netPl\n'
               b'A;10;0;2\nB;-1;0;2\nC;10;4;invalid\n')
    operations = parse_operations(payload)
    assert len(operations) == 1
    assert operations[0]['stake'] == '10'
