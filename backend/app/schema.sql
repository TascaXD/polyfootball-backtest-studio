-- Partidas e metadados pré-jogo
CREATE TABLE IF NOT EXISTS matches (
    match_id VARCHAR PRIMARY KEY,
    source VARCHAR,                 -- 'football_data', 'football_charts', 'api_sports'
    league_id VARCHAR,
    league_name VARCHAR,
    season VARCHAR,
    kickoff_utc TIMESTAMP,
    home_team VARCHAR,
    away_team VARCHAR,
    ht_home INTEGER,
    ht_away INTEGER,
    ft_home INTEGER,
    ft_away INTEGER,
    close_odd_home DOUBLE,
    close_odd_draw DOUBLE,
    close_odd_away DOUBLE,
    close_ou25_over DOUBLE,
    close_ou25_under DOUBLE,
    close_goal_line DOUBLE,         -- linha asiática/total estimada
    home_win_prob_pre DOUBLE,       -- probabilidade sem vig
    favorite_side VARCHAR           -- 'HOME', 'AWAY', 'EVEN'
);

-- Eventos com timestamp (gols e cartões)
CREATE TABLE IF NOT EXISTS match_events (
    match_id VARCHAR,
    minute INTEGER,
    extra_minute INTEGER DEFAULT 0,
    event_type VARCHAR,             -- 'GOAL', 'RED_CARD'
    team_side VARCHAR               -- 'HOME', 'AWAY'
);

-- Snapshots minuto a minuto (estatísticas ao vivo quando disponíveis + estado do placar)
CREATE TABLE IF NOT EXISTS match_minutes (
    match_id VARCHAR,
    minute INTEGER,
    score_h INTEGER,
    score_a INTEGER,
    red_h INTEGER DEFAULT 0,
    red_a INTEGER DEFAULT 0,
    att_h INTEGER,
    att_a INTEGER,
    datt_h INTEGER,
    datt_a INTEGER,
    shots_h INTEGER,
    shots_a INTEGER,
    sot_h INTEGER,
    sot_a INTEGER,
    corners_h INTEGER,
    corners_a INTEGER,
    xg_h DOUBLE,
    xg_a DOUBLE,
    poss_h DOUBLE,
    has_live_stats BOOLEAN DEFAULT FALSE
);

-- Mapeamento de mercados da Polymarket para partidas
CREATE TABLE IF NOT EXISTS polymarket_markets (
    market_id VARCHAR PRIMARY KEY,
    match_id VARCHAR,               -- FK lógica (fuzzy match time + data)
    market_type VARCHAR,            -- 'MATCH_ODDS_HOME', 'MATCH_ODDS_DRAW', 'MATCH_ODDS_AWAY', 'OU_2_5', 'OU_0_5_HT', etc.
    condition_id VARCHAR,
    token_yes_id VARCHAR,
    token_no_id VARCHAR,
    question VARCHAR,
    resolved_outcome VARCHAR,       -- 'YES', 'NO', 'VOID', NULL
    volume_usdc DOUBLE
);

-- Série histórica de preços 1m (CLOB /prices-history)
CREATE TABLE IF NOT EXISTS polymarket_prices_1m (
    token_id VARCHAR,
    ts_utc TIMESTAMP,
    price_mid DOUBLE
);

-- Snapshots de Order Book L2 (WebSocket ao vivo - Fase 2)
CREATE TABLE IF NOT EXISTS polymarket_book_l2 (
    token_id VARCHAR,
    ts_utc TIMESTAMP,
    best_bid DOUBLE,
    bid_size DOUBLE,
    best_ask DOUBLE,
    ask_size DOUBLE,
    spread_bps DOUBLE
);

-- Histórico de estratégias salvas e backtests executados
CREATE TABLE IF NOT EXISTS strategies (
    strategy_id VARCHAR PRIMARY KEY,
    name VARCHAR,
    version INTEGER,
    config_json JSON,
    created_at TIMESTAMP
);

-- Registro de apostas reais (Fase 3 - Forward Test / Dashboard)
CREATE TABLE IF NOT EXISTS real_bets_log (
    bet_id VARCHAR PRIMARY KEY,
    strategy_id VARCHAR,
    match_id VARCHAR,
    minute INTEGER,
    side VARCHAR,                   -- 'BACK' / 'LAY'
    order_type VARCHAR,             -- 'MAKER' / 'TAKER'
    requested_price DOUBLE,
    filled_price DOUBLE,
    shares DOUBLE,
    fee_paid_usdc DOUBLE,
    pnl_usdc DOUBLE,
    executed_at TIMESTAMP
);
