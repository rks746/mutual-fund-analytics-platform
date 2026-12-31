-- Ten analytical queries for the Bluestock mutual fund warehouse.
-- Units are in the column aliases. Scheme AUM is crore; fund-house AUM is lakh crore.

-- 1. Top 5 schemes by scheme-level AUM (crore, not lakh crore).
SELECT
    f.scheme_name,
    f.fund_house,
    f.plan,
    p.aum_crore
FROM fact_performance AS p
JOIN dim_fund AS f ON f.amfi_code = p.amfi_code
ORDER BY p.aum_crore DESC
LIMIT 5;

-- 2. Average observed (trading-day) NAV by scheme and month.
SELECT
    d.year,
    d.month,
    f.scheme_name,
    ROUND(AVG(n.nav), 4) AS avg_nav
FROM fact_nav AS n
JOIN dim_date AS d ON d.date_key = n.nav_date
JOIN dim_fund AS f ON f.amfi_code = n.amfi_code
WHERE n.is_trading_day = 1
GROUP BY d.year, d.month, f.scheme_name
ORDER BY d.year, d.month, f.scheme_name;

-- 3. Industry SIP inflow and year-on-year growth. Early months are NULL because no prior year exists.
SELECT
    month_start,
    sip_inflow_crore,
    yoy_growth_pct,
    sip_aum_lakh_crore
FROM fact_sip_inflows
ORDER BY month_start;

-- 4. Transaction amount by state, split into purchases and redemptions (INR crore).
SELECT
    state,
    ROUND(SUM(CASE WHEN transaction_type = 'SIP' THEN amount_inr ELSE 0 END) / 10000000.0, 2) AS sip_crore,
    ROUND(SUM(CASE WHEN transaction_type = 'Lumpsum' THEN amount_inr ELSE 0 END) / 10000000.0, 2) AS lumpsum_crore,
    ROUND(SUM(CASE WHEN transaction_type = 'Redemption' THEN amount_inr ELSE 0 END) / 10000000.0, 2) AS redemption_crore,
    COUNT(*) AS txn_count
FROM fact_transactions
GROUP BY state
ORDER BY sip_crore DESC;

-- 5. Schemes with an expense ratio under 1 percent.
SELECT
    amfi_code,
    scheme_name,
    fund_house,
    plan,
    category,
    expense_ratio_pct
FROM dim_fund
WHERE expense_ratio_pct < 1
ORDER BY expense_ratio_pct;

-- 6. Latest fund-house AUM. Values are lakh crore (1 lakh crore = 100,000 crore).
SELECT
    fund_house,
    aum_lakh_crore,
    aum_crore,
    num_schemes
FROM fact_aum
WHERE aum_date = (SELECT MAX(aum_date) FROM fact_aum)
ORDER BY aum_lakh_crore DESC;

-- 7. Direct versus Regular average expense ratio (percent).
SELECT
    plan,
    COUNT(*) AS schemes,
    ROUND(AVG(expense_ratio_pct), 3) AS avg_expense_ratio_pct,
    ROUND(MIN(expense_ratio_pct), 3) AS min_expense_ratio_pct,
    ROUND(MAX(expense_ratio_pct), 3) AS max_expense_ratio_pct
FROM dim_fund
GROUP BY plan
ORDER BY avg_expense_ratio_pct;

-- 8. Net investor flow by year: purchases minus redemptions (INR crore).
SELECT
    d.year,
    ROUND(SUM(CASE WHEN t.transaction_type IN ('SIP', 'Lumpsum') THEN t.amount_inr ELSE 0 END) / 10000000.0, 2) AS purchase_crore,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Redemption' THEN t.amount_inr ELSE 0 END) / 10000000.0, 2) AS redemption_crore,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Redemption' THEN -t.amount_inr ELSE t.amount_inr END) / 10000000.0, 2) AS net_flow_crore
FROM fact_transactions AS t
JOIN dim_date AS d ON d.date_key = t.txn_date
GROUP BY d.year
ORDER BY d.year;

-- 9. Average SIP size by age group (rupees per SIP transaction).
SELECT
    age_group,
    COUNT(*) AS sip_txns,
    ROUND(AVG(amount_inr), 0) AS avg_sip_inr,
    ROUND(SUM(amount_inr) / 10000000.0, 2) AS total_sip_crore
FROM fact_transactions
WHERE transaction_type = 'SIP'
GROUP BY age_group
ORDER BY avg_sip_inr DESC;

-- 10. FY25 category net inflows (crore), largest first. Source months are Apr 2024-Mar 2025 only.
SELECT
    category,
    ROUND(SUM(net_inflow_crore), 2) AS net_inflow_crore
FROM fact_category_inflows
GROUP BY category
ORDER BY net_inflow_crore DESC;
