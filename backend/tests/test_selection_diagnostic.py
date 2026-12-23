import pytest

from backend.app.walk_forward import selection_diagnostic


def test_block_diagnostic_is_reproducible_and_preserves_variant_dependence():
    series = [[1, -2, 3, 0, 2], [0, 1, -1, 2, 0]]
    first = selection_diagnostic(series)
    assert first == selection_diagnostic(series)
    assert first['max_mean_daily_profit'] == pytest.approx(.8)
    assert 0 < first['tail_fraction'] <= 1
    assert selection_diagnostic([series[0], series[0]])['tail_fraction'] == selection_diagnostic(
        [series[0]])['tail_fraction']


def test_insufficient_days_and_invalid_dimensions():
    assert selection_diagnostic([[1, 2]]) is None
    with pytest.raises(ValueError):
        selection_diagnostic([[1, 2, 3], [1, 2]])
