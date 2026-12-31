"""Performance, risk, and investor metrics computed from cleaned tables.

CAGR, Sharpe, and tracking error use 252 trading days. Weekend forward-fills
are excluded by keeping `is_trading_day == 1`.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from scripts.config import DB_PATH, PROCESSED_DIR, RISK_FREE_RATE, TRADING_DAYS

RF_DAILY = RISK_FREE_RATE / TRADING_DAYS


def load_processed() -> dict[str, pd.DataFrame]:
    """Read the cleaned CSV exports."""
    names = {
        "funds": "fund_master.csv",
        "nav": "nav_history.csv",
        "performance": "scheme_performance.csv",
        "transactions": "investor_transactions.csv",
        "holdings": "portfolio_holdings.csv",
        "benchmarks": "benchmark_indices.csv",
        "aum": "aum_by_fund_house.csv",
        "sip": "monthly_sip_inflows.csv",
        "category": "category_inflows.csv",
        "folios": "industry_folio_count.csv",
    }
    frames = {key: pd.read_csv(PROCESSED_DIR / filename) for key, filename in names.items()}
    frames["nav"]["date"] = pd.to_datetime(frames["nav"]["date"])
    frames["benchmarks"]["index_date"] = pd.to_datetime(frames["benchmarks"]["index_date"])
    frames["transactions"]["txn_date"] = pd.to_datetime(frames["transactions"]["txn_date"])
    return frames


def trading_nav(nav: pd.DataFrame) -> pd.DataFrame:
    """Observed trading-day NAV, sorted for return calculations."""
    frame = nav.loc[nav["is_trading_day"] == 1, ["amfi_code", "date", "nav"]].copy()
    return frame.sort_values(["amfi_code", "date"]).reset_index(drop=True)


def add_daily_returns(nav: pd.DataFrame) -> pd.DataFrame:
    """daily_return = nav_t / nav_t-1 - 1 within each scheme."""
    frame = nav.sort_values(["amfi_code", "date"]).copy()
    frame["daily_return"] = frame.groupby("amfi_code")["nav"].pct_change()
    return frame


def _cagr(start: float, end: float, trading_steps: int) -> float:
    if trading_steps <= 0 or start <= 0 or pd.isna(start) or pd.isna(end):
        return np.nan
    return float((end / start) ** (TRADING_DAYS / trading_steps) - 1)


def window_cagr(nav: pd.Series, window: int) -> float:
    """CAGR using `window` trading-day steps ending on the latest NAV."""
    if len(nav) <= window:
        return np.nan
    return _cagr(float(nav.iloc[-1 - window]), float(nav.iloc[-1]), window)


def sharpe_ratio(returns: pd.Series) -> float:
    """(mean excess daily return) / std(daily return) * sqrt(252). Rf = 6.5%."""
    series = returns.dropna()
    volatility = series.std(ddof=1)
    if len(series) < 30 or volatility == 0 or pd.isna(volatility):
        return np.nan
    return float(((series.mean() - RF_DAILY) / volatility) * np.sqrt(TRADING_DAYS))


def sortino_ratio(returns: pd.Series) -> float:
    """Sharpe-style ratio whose denominator is the std of negative return days only."""
    series = returns.dropna()
    downside = series[series < 0]
    if len(series) < 30 or len(downside) < 5:
        return np.nan
    downside_std = downside.std(ddof=1)
    if downside_std == 0 or pd.isna(downside_std):
        return np.nan
    return float(((series.mean() - RF_DAILY) / downside_std) * np.sqrt(TRADING_DAYS))


def max_drawdown(nav: pd.Series, dates: pd.Series) -> tuple[float, str | None, str | None]:
    """Minimum of NAV / running peak - 1, with the peak-to-trough dates."""
    running_max = nav.cummax()
    drawdown = nav / running_max - 1
    trough_loc = int(drawdown.to_numpy().argmin())
    trough_date = pd.Timestamp(dates.iloc[trough_loc])
    peak_slice = nav.iloc[: trough_loc + 1]
    peak_loc = int(peak_slice.to_numpy().argmax())
    peak_date = pd.Timestamp(dates.iloc[peak_loc])
    return float(drawdown.iloc[trough_loc]), peak_date.strftime("%Y-%m-%d"), trough_date.strftime("%Y-%m-%d")


def _aligned_returns(fund_returns: pd.Series, bench_returns: pd.Series) -> tuple[pd.Series, pd.Series]:
    joined = pd.concat([fund_returns.rename("fund"), bench_returns.rename("bench")], axis=1).dropna()
    return joined["fund"], joined["bench"]


def alpha_beta(fund_returns: pd.Series, bench_returns: pd.Series) -> dict[str, float]:
    """OLS of fund daily returns on benchmark returns. Alpha is the intercept annualised x 252."""
    fund, bench = _aligned_returns(fund_returns, bench_returns)
    if len(fund) < 30 or bench.nunique() < 2:
        return {"alpha_annual_pct": np.nan, "beta": np.nan, "r_squared": np.nan}
    slope, intercept, r_value, _p_value, _stderr = stats.linregress(bench.to_numpy(), fund.to_numpy())
    return {
        "alpha_annual_pct": float(intercept * TRADING_DAYS * 100),
        "beta": float(slope),
        "r_squared": float(r_value**2),
    }


def tracking_error(fund_returns: pd.Series, bench_returns: pd.Series) -> float:
    """Annualised tracking error in percent: std(fund - benchmark) * sqrt(252)."""
    fund, bench = _aligned_returns(fund_returns, bench_returns)
    if len(fund) < 30:
        return np.nan
    return float((fund - bench).std(ddof=1) * np.sqrt(TRADING_DAYS) * 100)


def historical_var_cvar(returns: pd.Series) -> tuple[float, float]:
    """95% historical VaR and CVaR, as daily percent."""
    series = returns.dropna()
    var = float(series.quantile(0.05))
    tail = series[series <= var]
    cvar = float(tail.mean()) if len(tail) else np.nan
    return var * 100, cvar * 100


def rolling_sharpe(returns: pd.Series, window: int = 90) -> pd.Series:
    """Rolling Sharpe without a risk-free subtraction, as specified: mean/std * sqrt(252)."""
    roll = returns.rolling(window)
    return roll.mean() / roll.std(ddof=1) * np.sqrt(TRADING_DAYS)


def _score_percentiles(frame: pd.DataFrame) -> pd.DataFrame:
    scored = frame.copy()
    scored["rank_return_3yr"] = scored["cagr_3yr_pct"].rank(method="average", pct=True) * 100
    scored["rank_sharpe"] = scored["sharpe_ratio"].rank(method="average", pct=True) * 100
    scored["rank_alpha"] = scored["alpha_annual_pct"].rank(method="average", pct=True) * 100
    scored["rank_expense"] = scored["expense_ratio_pct"].rank(method="average", pct=True, ascending=False) * 100
    scored["rank_mdd"] = scored["max_drawdown_pct"].rank(method="average", pct=True) * 100
    scored["fund_score"] = (
        0.30 * scored["rank_return_3yr"]
        + 0.25 * scored["rank_sharpe"]
        + 0.20 * scored["rank_alpha"]
        + 0.15 * scored["rank_expense"]
        + 0.10 * scored["rank_mdd"]
    )
    return scored


def build_performance(frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return the scorecard, alpha/beta extract, and VaR/CVaR report."""
    nav = add_daily_returns(trading_nav(frames["nav"]))
    bench = frames["benchmarks"]
    nifty50 = bench.loc[bench["index_name"] == "NIFTY50"].set_index("index_date")["close_value"].sort_index()
    nifty100 = bench.loc[bench["index_name"] == "NIFTY100"].set_index("index_date")["close_value"].sort_index()
    n50_ret = nifty50.pct_change()
    n100_ret = nifty100.pct_change()

    funds = frames["funds"][
        ["amfi_code", "scheme_name", "fund_house", "category", "sub_category", "plan", "expense_ratio_pct", "risk_category"]
    ].copy()
    published = frames["performance"][["amfi_code", "aum_crore", "risk_grade", "expense_ratio_pct"]].rename(
        columns={"expense_ratio_pct": "published_expense_ratio_pct"}
    )

    rows: list[dict[str, Any]] = []
    for code, group in nav.groupby("amfi_code"):
        group = group.sort_values("date")
        prices = group["nav"].reset_index(drop=True)
        dates = group["date"].reset_index(drop=True)
        returns = group.set_index("date")["daily_return"]
        steps = len(prices) - 1
        drawdown, peak, trough = max_drawdown(prices, dates)
        factor = alpha_beta(returns, n100_ret)
        var_pct, cvar_pct = historical_var_cvar(returns)
        rows.append(
            {
                "amfi_code": int(code),
                "cagr_1yr_pct": window_cagr(prices, TRADING_DAYS) * 100,
                "cagr_3yr_pct": window_cagr(prices, TRADING_DAYS * 3) * 100,
                "cagr_5yr_pct": window_cagr(prices, TRADING_DAYS * 5) * 100,
                "cagr_full_pct": _cagr(float(prices.iloc[0]), float(prices.iloc[-1]), steps) * 100,
                "full_period_years": steps / TRADING_DAYS,
                "ann_vol_pct": float(returns.std(ddof=1) * np.sqrt(TRADING_DAYS) * 100),
                "sharpe_ratio": sharpe_ratio(returns),
                "sortino_ratio": sortino_ratio(returns),
                "alpha_annual_pct": factor["alpha_annual_pct"],
                "beta": factor["beta"],
                "r_squared": factor["r_squared"],
                "max_drawdown_pct": drawdown * 100,
                "mdd_peak_date": peak,
                "mdd_trough_date": trough,
                "te_nifty50_pct": tracking_error(returns, n50_ret),
                "te_nifty100_pct": tracking_error(returns, n100_ret),
                "var_95_daily_pct": var_pct,
                "cvar_95_daily_pct": cvar_pct,
                "return_obs": int(returns.notna().sum()),
                "extreme_return_days": int((returns.abs() > 0.08).sum()),
            }
        )
    metrics = pd.DataFrame(rows)
    scorecard = metrics.merge(funds, on="amfi_code", how="left")
    scorecard = scorecard.merge(published[["amfi_code", "aum_crore", "risk_grade"]], on="amfi_code", how="left")
    scorecard["risk_grade"] = scorecard["risk_grade"].fillna(scorecard["risk_category"])
    scorecard = _score_percentiles(scorecard)
    scorecard = scorecard.sort_values("fund_score", ascending=False).reset_index(drop=True)
    scorecard.insert(0, "score_rank", scorecard.index + 1)

    alpha_beta_cols = [
        "amfi_code",
        "scheme_name",
        "fund_house",
        "category",
        "alpha_annual_pct",
        "beta",
        "r_squared",
        "te_nifty50_pct",
        "te_nifty100_pct",
    ]
    var_cols = [
        "amfi_code",
        "scheme_name",
        "fund_house",
        "category",
        "sub_category",
        "var_95_daily_pct",
        "cvar_95_daily_pct",
        "ann_vol_pct",
        "max_drawdown_pct",
    ]
    returns = nav.loc[nav["daily_return"].notna(), ["amfi_code", "date", "nav", "daily_return"]].copy()
    returns["date"] = returns["date"].dt.strftime("%Y-%m-%d")
    returns.to_csv(PROCESSED_DIR / "daily_returns.csv", index=False)
    scorecard.to_csv(PROCESSED_DIR / "fund_scorecard.csv", index=False)
    scorecard[alpha_beta_cols].to_csv(PROCESSED_DIR / "alpha_beta.csv", index=False)
    scorecard[var_cols].sort_values("var_95_daily_pct").to_csv(PROCESSED_DIR / "var_cvar_report.csv", index=False)
    _store_computed_metrics(scorecard)
    return scorecard, scorecard[alpha_beta_cols], scorecard[var_cols]


def _store_computed_metrics(scorecard: pd.DataFrame) -> None:
    columns = [
        "amfi_code",
        "cagr_1yr_pct",
        "cagr_3yr_pct",
        "cagr_5yr_pct",
        "cagr_full_pct",
        "full_period_years",
        "ann_vol_pct",
        "sharpe_ratio",
        "sortino_ratio",
        "alpha_annual_pct",
        "beta",
        "r_squared",
        "max_drawdown_pct",
        "mdd_peak_date",
        "mdd_trough_date",
        "te_nifty50_pct",
        "te_nifty100_pct",
        "var_95_daily_pct",
        "cvar_95_daily_pct",
        "fund_score",
        "rank_return_3yr",
        "rank_sharpe",
        "rank_alpha",
        "rank_expense",
        "rank_mdd",
    ]
    frame = scorecard[columns].copy()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM fact_computed_metrics")
        frame.to_sql("fact_computed_metrics", conn, if_exists="append", index=False)


def investor_cohorts(transactions: pd.DataFrame, funds: pd.DataFrame) -> pd.DataFrame:
    """One row per first-transaction year: SIP size, money invested, and favourite scheme."""
    tx = transactions.copy()
    first_year = tx.groupby("investor_id")["txn_date"].min().dt.year.rename("cohort_year")
    tx = tx.join(first_year, on="investor_id")
    purchases = tx[tx["transaction_type"].isin(["SIP", "Lumpsum"])]
    sip = tx[tx["transaction_type"] == "SIP"]
    invested = purchases.groupby("cohort_year")["amount_inr"].sum()
    avg_sip = sip.groupby("cohort_year")["amount_inr"].mean()
    investors = tx.groupby("cohort_year")["investor_id"].nunique()
    sip_by_fund = (
        sip.groupby(["cohort_year", "amfi_code"])["amount_inr"].sum().reset_index()
    )
    top = sip_by_fund.sort_values("amount_inr", ascending=False).drop_duplicates("cohort_year")
    names = funds.set_index("amfi_code")["scheme_name"]
    summary = pd.DataFrame(
        {
            "cohort_year": invested.index,
            "investors": investors.reindex(invested.index).to_numpy(),
            "avg_sip_inr": avg_sip.reindex(invested.index).to_numpy(),
            "total_invested_crore": invested.to_numpy() / 1e7,
        }
    )
    summary = summary.merge(top[["cohort_year", "amfi_code"]], on="cohort_year", how="left")
    summary["top_scheme"] = summary["amfi_code"].map(names)
    summary = summary.drop(columns=["amfi_code"])
    summary.to_csv(PROCESSED_DIR / "investor_cohorts.csv", index=False)
    return summary


def sip_continuity(transactions: pd.DataFrame) -> pd.DataFrame:
    """Flag investors with 6+ SIPs whose average gap exceeds 35 days."""
    sip = transactions.loc[transactions["transaction_type"] == "SIP", ["investor_id", "txn_date"]].copy()
    sip = sip.sort_values(["investor_id", "txn_date"])
    counts = sip.groupby("investor_id").size()
    eligible_ids = counts[counts >= 6].index
    eligible = sip[sip["investor_id"].isin(eligible_ids)].copy()
    eligible["gap_days"] = eligible.groupby("investor_id")["txn_date"].diff().dt.days
    summary = eligible.groupby("investor_id").agg(
        sip_count=("txn_date", "size"),
        avg_gap_days=("gap_days", "mean"),
        max_gap_days=("gap_days", "max"),
    )
    summary = summary.reset_index()
    summary["continuity_flag"] = np.where(summary["avg_gap_days"] > 35, "at-risk", "on-track")
    summary.to_csv(PROCESSED_DIR / "sip_continuity.csv", index=False)
    return summary


def sector_hhi(holdings: pd.DataFrame, funds: pd.DataFrame) -> pd.DataFrame:
    """Herfindahl-Hirschman index from portfolio weights. 1 = a single holding."""
    frame = holdings.copy()
    frame["weight"] = frame["weight_pct"] / 100.0
    hhi = frame.groupby("amfi_code")["weight"].apply(lambda weights: float(np.sum(np.square(weights))))
    summary = hhi.rename("hhi").reset_index()
    summary = summary.merge(
        funds[["amfi_code", "scheme_name", "fund_house", "category", "sub_category"]],
        on="amfi_code",
        how="left",
    )
    summary = summary.sort_values("hhi", ascending=False)
    summary.to_csv(PROCESSED_DIR / "sector_hhi.csv", index=False)
    return summary


def run_metrics() -> dict[str, pd.DataFrame]:
    """Compute and persist every analytical table used downstream."""
    frames = load_processed()
    scorecard, alpha, var_report = build_performance(frames)
    cohorts = investor_cohorts(frames["transactions"], frames["funds"])
    continuity = sip_continuity(frames["transactions"])
    hhi = sector_hhi(frames["holdings"], frames["funds"])
    return {
        "scorecard": scorecard,
        "alpha_beta": alpha,
        "var": var_report,
        "cohorts": cohorts,
        "continuity": continuity,
        "hhi": hhi,
        "frames": frames,
    }
