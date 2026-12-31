# Data dictionary

Cleaned CSVs in data/processed share these column names (nav_history.csv uses `date` for `nav_date`).

## dim_fund

Source: 01_fund_master.csv

| Column | Type | Business definition |
|---|---|---|
| amfi_code | INTEGER | AMFI scheme code (join key) |
| fund_house | TEXT | Fund house |
| scheme_name | TEXT | Scheme name |
| category | TEXT | Category |
| sub_category | TEXT | Sub category |
| plan | TEXT | Plan |
| launch_date | TEXT | Launch date |
| benchmark | TEXT | Benchmark |
| expense_ratio_pct | REAL | Annual expense ratio, percent |
| exit_load_pct | REAL | Exit load (percent) |
| min_sip_amount | INTEGER | Min sip amount |
| min_lumpsum_amount | INTEGER | Min lumpsum amount |
| fund_manager | TEXT | Fund manager |
| risk_category | TEXT | Risk category |
| sebi_category_code | TEXT | Sebi category code |

## dim_date

Source: derived calendar

| Column | Type | Business definition |
|---|---|---|
| date_key | TEXT | Date key |
| year | INTEGER | Year |
| quarter | INTEGER | Quarter |
| month | INTEGER | Month |
| month_name | TEXT | Month name |
| day | INTEGER | Day |
| weekday_name | TEXT | Weekday name |
| is_weekend | INTEGER | Is weekend |
| is_trading_day | INTEGER | 1 if an exchange trading day |
| fiscal_year | INTEGER | Indian FY, ending year |

## fact_nav

Source: 02_nav_history.csv

| Column | Type | Business definition |
|---|---|---|
| amfi_code | INTEGER | AMFI scheme code (join key) |
| nav_date | TEXT | NAV calendar date |
| nav | REAL | Net asset value per unit, INR |
| is_trading_day | INTEGER | 1 if an exchange trading day |
| was_filled | INTEGER | 1 if NAV was forward-filled |

## fact_aum

Source: 03_aum_by_fund_house.csv

| Column | Type | Business definition |
|---|---|---|
| aum_date | TEXT | Aum date |
| fund_house | TEXT | Fund house |
| aum_lakh_crore | REAL | Fund-house AUM, lakh crore |
| aum_crore | REAL | Assets under management, crore |
| num_schemes | INTEGER | Num schemes |

## fact_sip_inflows

Source: 04_monthly_sip_inflows.csv

| Column | Type | Business definition |
|---|---|---|
| month_start | TEXT | Month start |
| sip_inflow_crore | REAL | Sip inflow crore |
| active_sip_accounts_crore | REAL | Active sip accounts crore |
| new_sip_accounts_lakh | REAL | New sip accounts lakh |
| sip_aum_lakh_crore | REAL | Sip aum lakh crore |
| yoy_growth_pct | REAL | Yoy growth (percent) |

## fact_category_inflows

Source: 05_category_inflows.csv

| Column | Type | Business definition |
|---|---|---|
| month_start | TEXT | Month start |
| category | TEXT | Category |
| net_inflow_crore | REAL | Net inflow crore |

## fact_folios

Source: 06_industry_folio_count.csv

| Column | Type | Business definition |
|---|---|---|
| month_start | TEXT | Month start |
| total_folios_crore | REAL | Total folios crore |
| equity_folios_crore | REAL | Equity folios crore |
| debt_folios_crore | REAL | Debt folios crore |
| hybrid_folios_crore | REAL | Hybrid folios crore |
| others_folios_crore | REAL | Others folios crore |

## fact_performance

Source: 07_scheme_performance.csv

| Column | Type | Business definition |
|---|---|---|
| amfi_code | INTEGER | AMFI scheme code (join key) |
| return_1yr_pct | REAL | Return 1yr (percent) |
| return_3yr_pct | REAL | Return 3yr (percent) |
| return_5yr_pct | REAL | Return 5yr (percent) |
| benchmark_3yr_pct | REAL | Benchmark 3yr (percent) |
| published_alpha | REAL | Published alpha |
| published_beta | REAL | Published beta |
| published_sharpe | REAL | Published sharpe |
| published_sortino | REAL | Published sortino |
| std_dev_ann_pct | REAL | Std dev ann (percent) |
| max_drawdown_pct | REAL | Max drawdown (percent) |
| aum_crore | REAL | Assets under management, crore |
| expense_ratio_pct | REAL | Annual expense ratio, percent |
| morningstar_rating | INTEGER | Morningstar rating |
| risk_grade | TEXT | Risk grade |
| expense_ratio_flag | TEXT | Expense ratio flag |

## fact_transactions

Source: 08_investor_transactions.csv

| Column | Type | Business definition |
|---|---|---|
| txn_id | INTEGER | Txn id |
| investor_id | TEXT | Investor identifier |
| txn_date | TEXT | Txn date |
| amfi_code | INTEGER | AMFI scheme code (join key) |
| transaction_type | TEXT | SIP, Lumpsum or Redemption |
| amount_inr | REAL | Transaction amount, INR |
| state | TEXT | State |
| city | TEXT | City |
| city_tier | TEXT | T30 (top 30 cities) or B30 (beyond) |
| age_group | TEXT | Age group |
| gender | TEXT | Gender |
| annual_income_lakh | REAL | Annual income lakh |
| payment_mode | TEXT | Payment mode |
| kyc_status | TEXT | Verified, Pending or Rejected |

## fact_holdings

Source: 09_portfolio_holdings.csv

| Column | Type | Business definition |
|---|---|---|
| amfi_code | INTEGER | AMFI scheme code (join key) |
| stock_symbol | TEXT | Stock symbol |
| stock_name | TEXT | Stock name |
| sector | TEXT | Sector |
| weight_pct | REAL | Weight (percent) |
| market_value_crore | REAL | Market value crore |
| current_price_inr | REAL | Current price inr |
| portfolio_date | TEXT | Portfolio date |

## fact_benchmark

Source: 10_benchmark_indices.csv

| Column | Type | Business definition |
|---|---|---|
| index_date | TEXT | Index date |
| index_name | TEXT | Index name |
| close_value | REAL | Close value |

## fact_computed_metrics

Source: computed by scripts/metrics.py

| Column | Type | Business definition |
|---|---|---|
| amfi_code | INTEGER | AMFI scheme code (join key) |
| cagr_1yr_pct | REAL | Cagr 1yr (percent) |
| cagr_3yr_pct | REAL | Cagr 3yr (percent) |
| cagr_5yr_pct | REAL | Cagr 5yr (percent) |
| cagr_full_pct | REAL | Cagr full (percent) |
| full_period_years | REAL | Full period years |
| ann_vol_pct | REAL | Ann vol (percent) |
| sharpe_ratio | REAL | Sharpe ratio |
| sortino_ratio | REAL | Sortino ratio |
| alpha_annual_pct | REAL | Alpha annual (percent) |
| beta | REAL | Beta |
| r_squared | REAL | R squared |
| max_drawdown_pct | REAL | Max drawdown (percent) |
| mdd_peak_date | TEXT | Mdd peak date |
| mdd_trough_date | TEXT | Mdd trough date |
| te_nifty50_pct | REAL | Te nifty50 (percent) |
| te_nifty100_pct | REAL | Te nifty100 (percent) |
| var_95_daily_pct | REAL | Var 95 daily (percent) |
| cvar_95_daily_pct | REAL | Cvar 95 daily (percent) |
| fund_score | REAL | Composite 0-100 score |
| rank_return_3yr | REAL | Rank return 3yr |
| rank_sharpe | REAL | Rank sharpe |
| rank_alpha | REAL | Rank alpha |
| rank_expense | REAL | Rank expense |
| rank_mdd | REAL | Rank mdd |
