-- Bluestock mutual fund star schema (SQLite)
-- Grain notes and units are documented in reports/data_dictionary.md.
-- Scheme AUM is in crore. Fund-house AUM is stored as both lakh crore and crore.

PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS vw_nav_trading;
DROP TABLE IF EXISTS fact_computed_metrics;
DROP TABLE IF EXISTS fact_holdings;
DROP TABLE IF EXISTS fact_benchmark;
DROP TABLE IF EXISTS fact_folios;
DROP TABLE IF EXISTS fact_category_inflows;
DROP TABLE IF EXISTS fact_sip_inflows;
DROP TABLE IF EXISTS fact_aum;
DROP TABLE IF EXISTS fact_performance;
DROP TABLE IF EXISTS fact_transactions;
DROP TABLE IF EXISTS fact_nav;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_fund;

CREATE TABLE dim_fund (
    amfi_code            INTEGER PRIMARY KEY,
    fund_house           TEXT NOT NULL,
    scheme_name          TEXT NOT NULL,
    category             TEXT NOT NULL,
    sub_category         TEXT NOT NULL,
    plan                 TEXT NOT NULL,
    launch_date          TEXT,
    benchmark            TEXT,
    expense_ratio_pct    REAL,
    exit_load_pct        REAL,
    min_sip_amount       INTEGER,
    min_lumpsum_amount   INTEGER,
    fund_manager         TEXT,
    risk_category        TEXT,
    sebi_category_code   TEXT
);

CREATE TABLE dim_date (
    date_key       TEXT PRIMARY KEY,          -- YYYY-MM-DD
    year           INTEGER NOT NULL,
    quarter        INTEGER NOT NULL,
    month          INTEGER NOT NULL,
    month_name     TEXT NOT NULL,
    day            INTEGER NOT NULL,
    weekday_name   TEXT NOT NULL,
    is_weekend     INTEGER NOT NULL,
    is_trading_day INTEGER NOT NULL,
    fiscal_year    INTEGER NOT NULL           -- Indian FY ending year (Apr-Mar)
);

CREATE TABLE fact_nav (
    amfi_code       INTEGER NOT NULL,
    nav_date        TEXT NOT NULL,
    nav             REAL NOT NULL CHECK (nav > 0),
    is_trading_day  INTEGER NOT NULL,
    was_filled      INTEGER NOT NULL,         -- 1 when weekend/holiday NAV was forward-filled
    PRIMARY KEY (amfi_code, nav_date),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (nav_date) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_transactions (
    txn_id              INTEGER PRIMARY KEY,
    investor_id         TEXT NOT NULL,
    txn_date            TEXT NOT NULL,
    amfi_code           INTEGER NOT NULL,
    transaction_type    TEXT NOT NULL CHECK (transaction_type IN ('SIP', 'Lumpsum', 'Redemption')),
    amount_inr          REAL NOT NULL CHECK (amount_inr > 0),
    state               TEXT,
    city                TEXT,
    city_tier           TEXT,
    age_group           TEXT,
    gender              TEXT,
    annual_income_lakh  REAL,
    payment_mode        TEXT,
    kyc_status          TEXT CHECK (kyc_status IN ('Verified', 'Pending', 'Rejected')),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (txn_date) REFERENCES dim_date (date_key)
);

-- Published snapshot from scheme_performance.csv (not the metrics recomputed in this project).
CREATE TABLE fact_performance (
    amfi_code             INTEGER PRIMARY KEY,
    return_1yr_pct        REAL,
    return_3yr_pct        REAL,
    return_5yr_pct        REAL,
    benchmark_3yr_pct     REAL,
    published_alpha       REAL,
    published_beta        REAL,
    published_sharpe      REAL,
    published_sortino     REAL,
    std_dev_ann_pct       REAL,
    max_drawdown_pct      REAL,
    aum_crore             REAL,
    expense_ratio_pct     REAL,
    morningstar_rating    INTEGER,
    risk_grade            TEXT,
    expense_ratio_flag    TEXT,
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code)
);

-- Fund-house grain. This is NOT scheme AUM. aum_lakh_crore * 100000 = aum_crore.
CREATE TABLE fact_aum (
    aum_date         TEXT NOT NULL,
    fund_house       TEXT NOT NULL,
    aum_lakh_crore   REAL NOT NULL,
    aum_crore        REAL NOT NULL,
    num_schemes      INTEGER,
    PRIMARY KEY (aum_date, fund_house),
    FOREIGN KEY (aum_date) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_sip_inflows (
    month_start                 TEXT PRIMARY KEY,
    sip_inflow_crore            REAL,
    active_sip_accounts_crore   REAL,
    new_sip_accounts_lakh       REAL,
    sip_aum_lakh_crore          REAL,
    yoy_growth_pct              REAL,
    FOREIGN KEY (month_start) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_category_inflows (
    month_start        TEXT NOT NULL,
    category           TEXT NOT NULL,
    net_inflow_crore   REAL,
    PRIMARY KEY (month_start, category),
    FOREIGN KEY (month_start) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_folios (
    month_start            TEXT PRIMARY KEY,
    total_folios_crore     REAL,
    equity_folios_crore    REAL,
    debt_folios_crore      REAL,
    hybrid_folios_crore    REAL,
    others_folios_crore    REAL,
    FOREIGN KEY (month_start) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_benchmark (
    index_date    TEXT NOT NULL,
    index_name    TEXT NOT NULL,
    close_value   REAL NOT NULL,
    PRIMARY KEY (index_date, index_name),
    FOREIGN KEY (index_date) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_holdings (
    amfi_code            INTEGER NOT NULL,
    stock_symbol         TEXT NOT NULL,
    stock_name           TEXT,
    sector               TEXT,
    weight_pct           REAL,
    market_value_crore   REAL,
    current_price_inr    REAL,
    portfolio_date       TEXT,
    PRIMARY KEY (amfi_code, stock_symbol),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code)
);

-- Metrics recomputed from NAV in this project. Names are distinct from fact_performance.
CREATE TABLE fact_computed_metrics (
    amfi_code            INTEGER PRIMARY KEY,
    cagr_1yr_pct         REAL,
    cagr_3yr_pct         REAL,
    cagr_5yr_pct         REAL,
    cagr_full_pct        REAL,
    full_period_years    REAL,
    ann_vol_pct          REAL,
    sharpe_ratio         REAL,
    sortino_ratio        REAL,
    alpha_annual_pct     REAL,
    beta                 REAL,
    r_squared            REAL,
    max_drawdown_pct     REAL,
    mdd_peak_date        TEXT,
    mdd_trough_date      TEXT,
    te_nifty50_pct       REAL,
    te_nifty100_pct      REAL,
    var_95_daily_pct     REAL,
    cvar_95_daily_pct    REAL,
    fund_score           REAL,
    rank_return_3yr      REAL,
    rank_sharpe          REAL,
    rank_alpha           REAL,
    rank_expense         REAL,
    rank_mdd             REAL,
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code)
);

CREATE INDEX idx_fact_nav_date ON fact_nav (nav_date);
CREATE INDEX idx_fact_txn_date ON fact_transactions (txn_date);
CREATE INDEX idx_fact_txn_state ON fact_transactions (state);
CREATE INDEX idx_fact_txn_type ON fact_transactions (transaction_type);

CREATE VIEW vw_nav_trading AS
SELECT *
FROM fact_nav
WHERE is_trading_day = 1;
