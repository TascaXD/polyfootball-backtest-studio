from backend.app.worldcup import timeline


def test_clock_excludes_overtime_and_rejects_inconsistent_scores():
    match = {'date': '2026-06-11', 'time': '20:00 UTC-6',
             'score': {'ht': [1, 0], 'ft': [1, 0]},
             'goals1': [{'minute': '45+2'}, {'minute': '106'}]}
    rows = timeline(match)
    assert rows[44][3] == '0-0'
    assert rows[46][3] == '1-0'
    assert rows[-1][3] == '1-0'
    assert rows[46][0] - rows[44][0] == 17 * 60 * 10**9
    match['score']['ft'] = [2, 0]
    assert timeline(match) == []
