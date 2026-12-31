# Power BI build guide

1. Get data > Text/CSV: load the ten cleaned files in `data/processed/`, plus `fund_scorecard.csv` and `daily_returns.csv`.
2. View > Themes > Browse: `bluestock_theme.json`. Insert > Image for the Bluestock logo.
3. Add a date table: `Calendar = CALENDAR(DATE(2022,1,1), DATE(2026,12,31))`, with `Year = YEAR(Calendar[Date])`.
4. Relationships (one-to-many): fund_master[amfi_code] to nav_history, daily_returns, investor_transactions,
   portfolio_holdings, scheme_performance, fund_scorecard. Calendar[Date] to each date column.

## Measures
s
    Latest AUM (lakh cr) = CALCULATE(SUM(aum_by_fund_house[aum_lakh_crore]), LASTDATE(aum_by_fund_house[aum_date]))
    Latest SIP (cr) = CALCULATE(SUM(monthly_sip_inflows[sip_inflow_crore]), LASTDATE(monthly_sip_inflows[month_start]))
    Latest Folios (cr) = CALCULATE(SUM(industry_folio_count[total_folios_crore]), LASTDATE(industry_folio_count[month_start]))
    Latest Schemes = CALCULATE(SUM(aum_by_fund_house[num_schemes]), LASTDATE(aum_by_fund_house[aum_date]))
    Avg SIP (INR) = CALCULATE(AVERAGE(investor_transactions[amount_inr]), investor_transactions[transaction_type] = "SIP")

The data gives 62.74 lakh crore and 1,522 schemes (ten fund houses), not the brief's 81 and 1,908.
Show the data's values, or label the brief's figures as external.

## Pages (two or more slicers each)

1. Industry: four cards; AUM line by date; AUM bar by fund house. Slicers: year, fund house.
2. Performance: scatter (x cagr_3yr_pct, y ann_vol_pct, size aum_crore); scorecard table; NAV vs benchmark line.
   Slicers: fund house, category, plan.
3. Investors: amount by state; type donut; average SIP by age; monthly count. Slicers: state, age group, city tier.
4. SIP and market: column + line chart (SIP inflow; Nifty 50 close on secondary axis); category x month matrix
   with colour formatting; top 5 categories (Top N filter). Slicers: year, category.

Drill-through: create a "NAV detail" page and drag fund_master[scheme_name] into its drill-through well.
Then File > Save as `bluestock_mf_dashboard.pbix`, File > Export > PDF, and screenshot each page.
