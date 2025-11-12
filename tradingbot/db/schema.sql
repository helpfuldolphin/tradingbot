-- Trading bot database schema
CREATE TABLE IF NOT EXISTS symbols (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    market_cap NUMERIC,
    float_shares NUMERIC,
    sector TEXT
);

CREATE TABLE IF NOT EXISTS filings_nlp (
    filing_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL REFERENCES symbols(symbol),
    filed_at TIMESTAMP NOT NULL,
    filing_type TEXT,
    headline TEXT,
    sentiment_score NUMERIC,
    summary TEXT,
    metadata JSONB DEFAULT '{}'::JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wsb_signals (
    signal_id TEXT PRIMARY KEY,
    captured_at TIMESTAMP NOT NULL,
    symbol TEXT NOT NULL REFERENCES symbols(symbol),
    mention_count INTEGER,
    sentiment_score NUMERIC,
    buzz_rank NUMERIC,
    raw_payload JSONB DEFAULT '{}'::JSONB
);

CREATE TABLE IF NOT EXISTS regime (
    regime_id TEXT PRIMARY KEY,
    as_of TIMESTAMP NOT NULL,
    regime_label TEXT NOT NULL,
    macro_theme TEXT,
    volatility_regime TEXT,
    liquidity_env TEXT,
    confidence NUMERIC,
    regime_features JSONB DEFAULT '{}'::JSONB,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
    ts TIMESTAMP NOT NULL,
    symbol TEXT NOT NULL REFERENCES symbols(symbol),
    edge TEXT NOT NULL,
    direction TEXT NOT NULL,
    entry NUMERIC NOT NULL,
    stop NUMERIC,
    tp NUMERIC,
    size_shares INT,
    risk_budget NUMERIC,
    evidence_score INT,
    reflexivity_score INT,
    metrics JSONB DEFAULT '{}'::JSONB,
    rationale TEXT,
    synthesis_reasoning TEXT,
    PRIMARY KEY (ts, symbol, edge, direction)
);

CREATE TABLE IF NOT EXISTS trades (
    trade_id TEXT PRIMARY KEY,
    opened_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    symbol TEXT NOT NULL REFERENCES symbols(symbol),
    direction TEXT NOT NULL,
    entry NUMERIC NOT NULL,
    stop NUMERIC,
    tp NUMERIC,
    size_shares INT,
    pnl NUMERIC,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS learning_feedback (
    trade_id TEXT PRIMARY KEY REFERENCES trades(trade_id),
    postmortem_notes TEXT,
    nlp_classification_error BOOLEAN,
    reflexivity_signal_error BOOLEAN,
    reviewed_date DATE
);

