# Data quality summary

Every AMFI code on the fund master is present in NAV history.

- Fund houses (10): Aditya Birla Sun Life MF, Axis Mutual Fund, DSP Mutual Fund, HDFC Mutual Fund, ICICI Prudential MF, Kotak Mahindra MF, Mirae Asset MF, Nippon India MF, SBI Mutual Fund, UTI Mutual Fund
- Categories: Debt, Equity
- Sub-categories: ELSS, Flexi Cap, Gilt, Index, Index/ETF, Large & Mid Cap, Large Cap, Liquid, Mid Cap, Short Duration, Small Cap, Value
- Risk grades: High, Low, Moderate, Moderately High, Very High
- AMFI code length: 6 to 6 digits.
- Orphan NAV codes: none.

## Anomalies

- monthly_sip_inflows.yoy_growth_pct is null for the first 12 months (2022); a prior year is not in the file.
- category_inflows covers Apr 2024-Mar 2025 only, so it cannot support a 2022-2025 heatmap without stating that limit.
- industry_folio_count is a quarterly-style series (21 points), not a row for every month.
- aum_by_fund_house is a snapshot table (9 dates), not a daily AUM series.
- nav_history contains weekdays only and matches the Nifty trading calendar; weekends are absent rather than stored as nulls.
- portfolio_holdings does not cover every scheme in fund_master (debt and a few other schemes have no stock rows).
- Fund-house AUM is in lakh crore. Scheme AUM in scheme_performance is in crore. Those units are not interchangeable.
- The ten fund houses in the Dec 2025 snapshot sum to about 62.7 lakh crore and 1,522 schemes, which is the sample total, not an all-India 81 lakh crore figure.
- AMFI codes in this file are 5-6 digit integers. Direct and Regular plans are separate codes; the plan is not a reliable suffix of the code.
- Risk is stored as risk_category on fund_master and risk_grade on scheme_performance. mfapi.in does not return a risk grade.

## Cleaning notes

- fund_master: fund_master rows dropped as incomplete or duplicate: 0
- nav_history: nav rows removed for nulls or NAV <= 0: 0
- nav_history: duplicate (amfi_code, date) NAV rows removed: 0
- nav_history: NAV rows created by forward-fill across weekends and gaps: 18320
- nav_history: trading-day NAV rows retained: 46000
- transactions: unmapped transaction_type values: none
- transactions: rows with KYC outside Verified/Pending/Rejected: 0
- transactions: transaction rows removed by validation: 0
- performance: non-numeric performance fields: none
- performance: expense ratios outside 0.1%-2.5%: 0
- aum: aum_lakh_crore is fund-house AUM. aum_crore on this table is the same quantity expressed in crore (lakh crore x 100,000).
- sip: SIP YoY left null for 12 months with no base year, rather than filled with zero.
- category: category inflow months span 2024-04-01 to 2025-03-01.
- folios: folio observations retained: 21
- holdings: schemes with holdings: 34
- benchmarks: benchmark series: ['BSE_SMALLCAP', 'CRISIL_GILT', 'CRISIL_LIQUID', 'NIFTY100', 'NIFTY50', 'NIFTY500', 'NIFTY_MIDCAP150']

## Load verification

- Trading-day NAV rows (46000) match the source file (46000): True.
- Calendar NAV rows after weekend forward-fill: 64320. These extra rows are flagged `was_filled = 1` and `is_trading_day = 0`.
- Fund master loaded: 40 of 40.
- Transactions loaded: 32778 of 32778.
- Scheme performance loaded: 40 of 40.
- Other fact tables match their source row counts (AUM, SIP, category inflows, folios, holdings, benchmarks).
