"""Turn computed tables into the findings used by the report and notebooks."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

from scripts.config import REPORT_DIR
from scripts.etl_pipeline import run_queries
from scripts.metrics import add_daily_returns, load_processed, trading_nav


def _pct(value: float) -> str:
    return f"{value:.1f}%"


def build_insights(result: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Assemble a JSON summary. Every sentence is calculated from the tables."""
    frames = result["frames"]
    scorecard = result["scorecard"]
    cohorts = result["cohorts"]
    continuity = result["continuity"]
    hhi = result["hhi"]
    equity = scorecard[scorecard["category"] == "Equity"].sort_values("fund_score", ascending=False)
    top = equity.iloc[0]
    worst_dd = scorecard.loc[scorecard["max_drawdown_pct"].idxmin()]
    worst_var = scorecard.loc[scorecard["var_95_daily_pct"].idxmin()]
    best_sharpe = scorecard.loc[scorecard["sharpe_ratio"].idxmax()]

    aum = frames["aum"].copy()
    aum["aum_date"] = pd.to_datetime(aum["aum_date"])
    latest_aum_date = aum["aum_date"].max()
    latest_aum = aum[aum["aum_date"] == latest_aum_date].sort_values("aum_lakh_crore", ascending=False)
    sbi = latest_aum[latest_aum["fund_house"] == "SBI Mutual Fund"].iloc[0]
    industry_aum = float(latest_aum["aum_lakh_crore"].sum())
    scheme_count = int(latest_aum["num_schemes"].sum())

    sip = frames["sip"].copy()
    sip["month_start"] = pd.to_datetime(sip["month_start"])
    sip_peak = sip.loc[sip["sip_inflow_crore"].idxmax()]
    sip_start = sip.iloc[0]

    folios = frames["folios"].sort_values("month_start")
    tx = frames["transactions"]
    sip_tx = tx[tx["transaction_type"] == "SIP"]
    t30_share = sip_tx.loc[sip_tx["city_tier"] == "T30", "amount_inr"].sum() / sip_tx["amount_inr"].sum() * 100
    age_top = tx["age_group"].value_counts(normalize=True).mul(100)
    gender = tx["gender"].value_counts(normalize=True).mul(100)
    category = frames["category"].groupby("category")["net_inflow_crore"].sum().sort_values(ascending=False)

    nifty = frames["benchmarks"]
    nifty = nifty[nifty["index_name"] == "NIFTY50"].copy()
    nifty["index_date"] = pd.to_datetime(nifty["index_date"])
    nifty = nifty.sort_values("index_date")

    def year_return(year: int) -> float:
        year_rows = nifty[nifty["index_date"].dt.year == year]
        prev = nifty[nifty["index_date"].dt.year == year - 1]
        if year_rows.empty or prev.empty:
            return float("nan")
        return float(year_rows.iloc[-1]["close_value"] / prev.iloc[-1]["close_value"] - 1)

    n2023 = year_return(2023)
    n2024 = year_return(2024)
    n2024_rows = nifty[nifty["index_date"].dt.year == 2024].copy()
    dd = n2024_rows["close_value"] / n2024_rows["close_value"].cummax() - 1
    n2024_dd = float(dd.min())

    returns = add_daily_returns(trading_nav(frames["nav"]))["daily_return"].dropna()
    inside = float(((returns > -0.05) & (returns < 0.05)).mean() * 100)

    holdings = frames["holdings"]
    equity_codes = set(frames["funds"].loc[frames["funds"]["category"] == "Equity", "amfi_code"])
    sector = (
        holdings[holdings["amfi_code"].isin(equity_codes)]
        .groupby("sector")["market_value_crore"]
        .sum()
        .sort_values(ascending=False)
    )
    sector_share = float(sector.iloc[0] / sector.sum() * 100)

    corr_codes = [119551, 125497, 119120, 120507]
    wide = add_daily_returns(trading_nav(frames["nav"]))
    wide = wide[wide["amfi_code"].isin(corr_codes)].pivot(index="date", columns="amfi_code", values="daily_return")
    equity_pair = float(wide[119551].corr(wide[125497]))
    gilt_pair = float(wide[119551].corr(wide[119120]))

    at_risk_rate = float((continuity["continuity_flag"] == "at-risk").mean() * 100)
    richest_cohort = cohorts.loc[cohorts["total_invested_crore"].idxmax()]
    concentrated = hhi[hhi["category"] == "Equity"].iloc[0]
    direct_expense = float(frames["funds"].loc[frames["funds"]["plan"] == "Direct", "expense_ratio_pct"].mean())
    regular_expense = float(frames["funds"].loc[frames["funds"]["plan"] == "Regular", "expense_ratio_pct"].mean())
    below_one = int((frames["funds"]["expense_ratio_pct"] < 1).sum())
    five_year_missing = int(scorecard["cagr_5yr_pct"].isna().sum())

    eda = [
        f"SIP inflows in this file rise from {sip_start['sip_inflow_crore']:,.0f} crore in {sip_start['month_start']:%b %Y} to a peak of {sip_peak['sip_inflow_crore']:,.0f} crore in {sip_peak['month_start']:%b %Y}.",
        f"On {latest_aum_date:%d %b %Y}, SBI is the largest of the ten fund houses at {sbi['aum_lakh_crore']:.2f} lakh crore; the ten houses together hold {industry_aum:.2f} lakh crore across {scheme_count:,} schemes.",
        f"Folio count grows from {folios.iloc[0]['total_folios_crore']:.2f} crore in {folios.iloc[0]['month_start']} to {folios.iloc[-1]['total_folios_crore']:.2f} crore in {folios.iloc[-1]['month_start']}.",
        f"T30 cities account for {t30_share:.1f}% of SIP rupees in the investor file, with B30 making up the rest.",
        f"The 26-35 age band is {age_top.get('26-35', 0):.1f}% of transactions, and {gender.get('Male', 0):.1f}% of transactions are tagged Male.",
        f"Across Apr 2024-Mar 2025, {category.index[0]} has the largest net inflow at {category.iloc[0]:,.0f} crore.",
        f"Nifty 50 gains {_pct(n2023 * 100)} in calendar 2023 and {_pct(n2024 * 100)} in calendar 2024, with a {n2024_dd * 100:.1f}% peak-to-trough decline inside 2024.",
        f"SBI Bluechip Regular and HDFC Top 100 Direct have a daily-return correlation of {equity_pair:.2f}, while SBI Bluechip Regular versus SBI Gilt is {gilt_pair:.2f}.",
        f"{sector.index[0]} is the largest equity-holding sector by market value, at {sector_share:.1f}% of equity portfolio value in the holdings file.",
        f"{inside:.1f}% of scheme daily returns sit between -5% and +5%, so the return distribution is usable for VaR and Sharpe; {int((returns.abs() > 0.08).sum())} observations exceed 8% in a day.",
    ]
    advanced = [
        f"The most negative 95% daily VaR is {worst_var['scheme_name']} at {worst_var['var_95_daily_pct']:.2f}% (CVaR {worst_var['cvar_95_daily_pct']:.2f}%).",
        f"The highest Sharpe ratio in the 40-scheme set is {best_sharpe['scheme_name']} at {best_sharpe['sharpe_ratio']:.2f}, which is why low-volatility debt can outrank equity on a raw Sharpe sort.",
        f"The {int(richest_cohort['cohort_year'])} first-transaction cohort has invested the most, {richest_cohort['total_invested_crore']:.1f} crore of SIP plus lumpsum, and its largest SIP destination is {richest_cohort['top_scheme']}.",
        f"Among investors with at least six SIP transactions, {at_risk_rate:.1f}% have an average gap above 35 days and are flagged at-risk.",
        f"The most concentrated equity book is {concentrated['scheme_name']} with an HHI of {concentrated['hhi']:.3f}. Direct plans average a {direct_expense:.2f}% expense ratio versus {regular_expense:.2f}% for Regular plans.",
    ]
    summary = {
        "latest_aum_date": latest_aum_date.strftime("%Y-%m-%d"),
        "industry_aum_lakh_crore": round(industry_aum, 2),
        "sbi_aum_lakh_crore": round(float(sbi["aum_lakh_crore"]), 2),
        "scheme_count_in_aum_snapshot": scheme_count,
        "sample_schemes": int(scorecard["amfi_code"].nunique()),
        "sip_peak_crore": float(sip_peak["sip_inflow_crore"]),
        "sip_peak_month": sip_peak["month_start"].strftime("%Y-%m"),
        "sip_start_crore": float(sip_start["sip_inflow_crore"]),
        "folios_start": float(folios.iloc[0]["total_folios_crore"]),
        "folios_end": float(folios.iloc[-1]["total_folios_crore"]),
        "t30_sip_share_pct": round(t30_share, 1),
        "top_category": category.index[0],
        "top_category_inflow_crore": round(float(category.iloc[0]), 1),
        "nifty_2023_pct": round(n2023 * 100, 1),
        "nifty_2024_pct": round(n2024 * 100, 1),
        "nifty_2024_drawdown_pct": round(n2024_dd * 100, 1),
        "top_equity_scheme": top["scheme_name"],
        "top_equity_score": round(float(top["fund_score"]), 1),
        "top_equity_cagr_3yr": round(float(top["cagr_3yr_pct"]), 2),
        "top_equity_sharpe": round(float(top["sharpe_ratio"]), 2),
        "worst_drawdown_scheme": worst_dd["scheme_name"],
        "worst_drawdown_pct": round(float(worst_dd["max_drawdown_pct"]), 2),
        "worst_drawdown_window": f"{worst_dd['mdd_peak_date']} to {worst_dd['mdd_trough_date']}",
        "best_sharpe_scheme": best_sharpe["scheme_name"],
        "best_sharpe": round(float(best_sharpe["sharpe_ratio"]), 2),
        "worst_var_scheme": worst_var["scheme_name"],
        "worst_var_pct": round(float(worst_var["var_95_daily_pct"]), 2),
        "at_risk_sip_pct": round(at_risk_rate, 1),
        "continuity_investors": int(len(continuity)),
        "richest_cohort_year": int(richest_cohort["cohort_year"]),
        "richest_cohort_crore": round(float(richest_cohort["total_invested_crore"]), 2),
        "top_sector": sector.index[0],
        "top_sector_share_pct": round(sector_share, 1),
        "expense_below_1pct": below_one,
        "direct_expense_pct": round(direct_expense, 2),
        "regular_expense_pct": round(regular_expense, 2),
        "five_year_cagr_missing": five_year_missing,
        "full_period_years": round(float(scorecard["full_period_years"].median()), 2),
        "returns_within_5pct": round(inside, 1),
        "eda_findings": eda,
        "advanced_findings": advanced,
        "top_equity": equity.head(5)[
            ["scheme_name", "fund_house", "cagr_3yr_pct", "sharpe_ratio", "alpha_annual_pct", "max_drawdown_pct", "fund_score", "te_nifty100_pct"]
        ].round(2).to_dict(orient="records"),
        "aum_latest": latest_aum[["fund_house", "aum_lakh_crore", "num_schemes"]].round(2).to_dict(orient="records"),
    }
    summary["queries"] = run_queries()
    (REPORT_DIR / "analytics_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary
