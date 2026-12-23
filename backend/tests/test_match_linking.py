from backend.app.match_linking import link_match


def test_linking_preserves_home_and_ambiguity():
    candidates = [{'id': '1', 'home': 'São Paulo', 'away': 'Santos',
                   'kickoff': '2026-01-01T15:00:00Z'}]
    assert link_match('Sao Paulo', 'Santos', '2026-01-01T12:00:00-03:00', candidates)['match_id'] == '1'
    assert link_match('Santos', 'Sao Paulo', '2026-01-01T15:00:00Z', candidates)['status'] == 'unmatched'
    assert link_match('Sao Paulo', 'Santos', '2026-01-01T15:00:00Z',
                      candidates * 2)['status'] == 'ambiguous'
