"""Static charts for the report and the chart exports named in the brief."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import seaborn as sns

from scripts.config import CHART_DIR, CORR_CODES, NAVY, PALETTE, ROLLING_SHARPE_CODES, TEAL, ensure_dirs
from scripts.metrics import add_daily_returns, load_processed, rolling_sharpe, trading_nav

sns.set_theme(style="whitegrid", context="notebook")
plt.rcParams.update(
    {
        "axes.titlesize": 13,
        "axes.titleweight": "semibold",
        "axes.labelsize": 10,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "font.size": 10,
    }
)


def _save(fig: plt.Figure, name: str) -> None:
    ensure_dirs()
    fig.savefig(CHART_DIR / name, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _short_name(name: str) -> str:
    text = name.replace(" Fund", "").replace(" - Growth", "")
    text = text.replace("Regular Plan", "Reg").replace("Direct Plan", "Dir")
    text = text.replace(" - Regular", " Reg").replace(" - Direct", " Dir")
    return text[:42]


def plot_nav_trends(frames: dict[str, pd.DataFrame], scorecard: pd.DataFrame) -> None:
    """Daily NAV indexed to 100, with the 2023 advance and the deepest 2024 decline shaded."""
    nav = trading_nav(frames["nav"])
    nifty = frames["benchmarks"]
    nifty = nifty.loc[nifty["index_name"] == "NIFTY50", ["index_date", "close_value"]].sort_values("index_date")
    nifty_2024 = nifty[(nifty["index_date"] >= "2024-01-01") & (nifty["index_date"] < "2025-01-01")].copy()
    running = nifty_2024["close_value"].cummax()
    dd = nifty_2024["close_value"] / running - 1
    trough = nifty_2024.iloc[int(dd.to_numpy().argmin())]["index_date"]
    peak = nifty_2024.iloc[: int(dd.to_numpy().argmin()) + 1]
    peak_date = peak.loc[peak["close_value"].idxmax(), "index_date"]

    indexed = nav.copy()
    indexed["level"] = indexed.groupby("amfi_code")["nav"].transform(lambda s: s / s.iloc[0] * 100)
    top_codes = scorecard.loc[scorecard["category"] == "Equity"].nlargest(5, "fund_score")["amfi_code"].tolist()
    fig = go.Figure()
    for code, group in indexed.groupby("amfi_code"):
        highlight = int(code) in top_codes
        fig.add_trace(
            go.Scatter(
                x=group["date"],
                y=group["level"],
                mode="lines",
                name=str(code),
                line={"width": 2.2 if highlight else 1, "color": NAVY if highlight else "#C5CED6"},
                opacity=1 if highlight else 0.45,
                hovertemplate="%{x|%Y-%m-%d}<br>Index %{y:.1f}<extra>" + str(code) + "</extra>",
            )
        )
    fig.add_vrect(x0="2023-01-01", x1="2023-12-31", fillcolor=TEAL, opacity=0.08, line_width=0, annotation_text="2023")
    fig.add_vrect(x0=peak_date, x1=trough, fillcolor="#B23A48", opacity=0.12, line_width=0, annotation_text="2024 decline")
    fig.update_layout(
        title="Scheme NAV indexed to 100 (trading days, 2022-2026)",
        xaxis_title="Date",
        yaxis_title="Indexed NAV",
        template="plotly_white",
        height=560,
        showlegend=False,
        margin={"l": 50, "r": 20, "t": 60, "b": 40},
    )
    fig.write_html(CHART_DIR / "nav_trends.html", include_plotlyjs="cdn")

    static = plt.figure(figsize=(11, 5.5))
    ax = static.add_subplot(111)
    for code, group in indexed.groupby("amfi_code"):
        color = NAVY if int(code) in top_codes else "#D0D7DE"
        ax.plot(group["date"], group["level"], color=color, linewidth=1.4 if int(code) in top_codes else 0.7)
    ax.axvspan(pd.Timestamp("2023-01-01"), pd.Timestamp("2023-12-31"), color=TEAL, alpha=0.08)
    ax.axvspan(pd.Timestamp(peak_date), pd.Timestamp(trough), color="#B23A48", alpha=0.12)
    ax.set_title("NAV indexed to 100, with 2023 highlighted and the 2024 Nifty peak-to-trough shaded")
    ax.set_ylabel("Indexed NAV")
    _save(static, "nav_trends.png")


def plot_aum(frames: dict[str, pd.DataFrame]) -> None:
    aum = frames["aum"].copy()
    aum["aum_date"] = pd.to_datetime(aum["aum_date"])
    aum["year"] = aum["aum_date"].dt.year
    latest = aum.sort_values("aum_date").groupby(["fund_house", "year"], as_index=False).tail(1)
    fig, ax = plt.subplots(figsize=(12, 6))
    sns.barplot(data=latest, x="fund_house", y="aum_lakh_crore", hue="year", palette="crest", ax=ax)
    ax.set_title("Fund-house AUM by year (lakh crore, last snapshot in each year)")
    ax.set_xlabel("")
    ax.set_ylabel("AUM (lakh crore)")
    ax.tick_params(axis="x", rotation=30)
    sbi = latest[(latest["fund_house"] == "SBI Mutual Fund") & (latest["year"] == latest["year"].max())]
    if not sbi.empty:
        value = float(sbi["aum_lakh_crore"].iloc[0])
        ax.text(
            0.99,
            0.98,
            f"SBI in {int(sbi['year'].iloc[0])}: {value:.2f} lakh crore",
            transform=ax.transAxes,
            ha="right",
            va="top",
            color=NAVY,
            fontsize=9,
            fontweight="semibold",
        )
    fig.tight_layout()
    _save(fig, "aum_growth_by_house.png")


def plot_sip(frames: dict[str, pd.DataFrame]) -> None:
    sip = frames["sip"].copy()
    sip["month_start"] = pd.to_datetime(sip["month_start"])
    peak = sip.loc[sip["sip_inflow_crore"].idxmax()]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=sip["month_start"],
            y=sip["sip_inflow_crore"],
            mode="lines+markers",
            name="SIP inflow",
            line={"color": TEAL, "width": 2.4},
            hovertemplate="%{x|%b %Y}<br>Rs %{y:,.0f} crore<extra></extra>",
        )
    )
    fig.add_annotation(
        x=peak["month_start"],
        y=peak["sip_inflow_crore"],
        text=f"Peak {peak['sip_inflow_crore']:,.0f} crore",
        showarrow=True,
        arrowhead=2,
        ax=40,
        ay=-40,
    )
    fig.update_layout(
        title="Monthly SIP inflow (crore)",
        template="plotly_white",
        height=480,
        yaxis_title="Rs crore",
        xaxis_title="",
    )
    fig.write_html(CHART_DIR / "sip_inflows.html", include_plotlyjs="cdn")

    static, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(sip["month_start"], sip["sip_inflow_crore"], color=TEAL, linewidth=2)
    ax.scatter([peak["month_start"]], [peak["sip_inflow_crore"]], color="#B23A48", zorder=3)
    ax.annotate(
        f"{peak['sip_inflow_crore']:,.0f} crore",
        (peak["month_start"], peak["sip_inflow_crore"]),
        textcoords="offset points",
        xytext=(-70, 12),
        color="#B23A48",
    )
    ax.set_title("Monthly SIP inflow, January 2022 to December 2025")
    ax.set_ylabel("Rs crore")
    _save(static, "sip_inflows.png")


def plot_category_heatmap(frames: dict[str, pd.DataFrame]) -> None:
    cat = frames["category"].copy()
    cat["month"] = pd.to_datetime(cat["month_start"]).dt.strftime("%Y-%m")
    pivot = cat.pivot(index="category", columns="month", values="net_inflow_crore")
    fig, ax = plt.subplots(figsize=(12, 5.5))
    sns.heatmap(pivot, cmap="RdYlGn", center=0, ax=ax, linewidths=0.3, linecolor="white")
    ax.set_title("Category net inflow (crore), Apr 2024 to Mar 2025")
    ax.set_xlabel("")
    ax.set_ylabel("")
    _save(fig, "category_inflow_heatmap.png")


def plot_demographics(frames: dict[str, pd.DataFrame]) -> None:
    tx = frames["transactions"]
    sip = tx[tx["transaction_type"] == "SIP"]
    age_order = ["18-25", "26-35", "36-45", "46-55", "56+"]

    counts = tx["age_group"].value_counts().reindex(age_order)
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.pie(counts, labels=counts.index, colors=PALETTE, autopct="%1.1f%%", startangle=90, wedgeprops={"width": 0.55})
    ax.set_title("Investor transactions by age group")
    _save(fig, "age_distribution_pie.png")

    fig, ax = plt.subplots(figsize=(8, 4.8))
    sns.boxplot(
        data=sip,
        x="age_group",
        y="amount_inr",
        order=age_order,
        color=TEAL,
        ax=ax,
        showfliers=False,
    )
    ax.set_title("SIP amount by age group (outliers hidden)")
    ax.set_xlabel("Age group")
    ax.set_ylabel("SIP amount (INR)")
    _save(fig, "sip_amount_by_age_box.png")

    gender = tx["gender"].value_counts()
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.pie(gender, labels=gender.index, colors=[NAVY, TEAL], autopct="%1.1f%%", startangle=90)
    ax.set_title("Transaction count by gender")
    _save(fig, "gender_split_pie.png")

    by_state = sip.groupby("state")["amount_inr"].sum().sort_values() / 1e7
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(by_state.index, by_state.values, color=NAVY)
    ax.set_title("SIP amount by state (crore)")
    ax.set_xlabel("Rs crore")
    _save(fig, "sip_by_state.png")

    tier = sip.groupby("city_tier")["amount_inr"].sum()
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.pie(tier, labels=tier.index, colors=[NAVY, "#C4A35A"], autopct="%1.1f%%", startangle=90)
    ax.set_title("SIP amount: T30 vs B30")
    _save(fig, "city_tier_pie.png")


def plot_folios(frames: dict[str, pd.DataFrame]) -> None:
    folios = frames["folios"].copy()
    folios["month_start"] = pd.to_datetime(folios["month_start"])
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(folios["month_start"], folios["total_folios_crore"], color=NAVY, marker="o", linewidth=2)
    start = folios.iloc[0]
    end = folios.iloc[-1]
    ax.annotate(f"{start['total_folios_crore']:.2f} cr", (start["month_start"], start["total_folios_crore"]), textcoords="offset points", xytext=(6, 8))
    ax.annotate(f"{end['total_folios_crore']:.2f} cr", (end["month_start"], end["total_folios_crore"]), textcoords="offset points", xytext=(-70, 8))
    for milestone in (15, 20, 25):
        crossed = folios[folios["total_folios_crore"] >= milestone]
        if crossed.empty:
            continue
        row = crossed.iloc[0]
        ax.scatter([row["month_start"]], [row["total_folios_crore"]], color="#B23A48", zorder=3)
        ax.annotate(f"{milestone} cr", (row["month_start"], row["total_folios_crore"]), textcoords="offset points", xytext=(4, -14), fontsize=8, color="#B23A48")
    ax.set_title("Industry folio count (crore)")
    ax.set_ylabel("Folios (crore)")
    _save(fig, "folio_growth.png")


def plot_correlation(frames: dict[str, pd.DataFrame]) -> None:
    returns = add_daily_returns(trading_nav(frames["nav"]))
    subset = returns[returns["amfi_code"].isin(CORR_CODES)]
    names = frames["funds"].set_index("amfi_code")["scheme_name"].map(_short_name)
    wide = subset.pivot(index="date", columns="amfi_code", values="daily_return")
    wide = wide.rename(columns=names)
    corr = wide.corr()
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(corr, cmap="vlag", center=0, vmin=-0.2, vmax=1, annot=True, fmt=".2f", ax=ax, annot_kws={"size": 7})
    ax.set_title("Daily-return correlation, 10 selected schemes")
    _save(fig, "return_correlation_heatmap.png")


def plot_sector_donut(frames: dict[str, pd.DataFrame]) -> None:
    equity_codes = set(frames["funds"].loc[frames["funds"]["category"] == "Equity", "amfi_code"])
    holdings = frames["holdings"][frames["holdings"]["amfi_code"].isin(equity_codes)]
    sector = holdings.groupby("sector")["market_value_crore"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.pie(sector, labels=sector.index, colors=PALETTE * 2, startangle=90, wedgeprops={"width": 0.45}, autopct="%1.1f%%", pctdistance=0.75, textprops={"fontsize": 8})
    ax.set_title("Equity holdings by sector (share of market value)")
    _save(fig, "sector_allocation_donut.png")


def plot_benchmark(frames: dict[str, pd.DataFrame], scorecard: pd.DataFrame) -> pd.DataFrame:
    """Growth of 100 for the top five equity scores versus Nifty 50 and Nifty 100."""
    equity = scorecard[scorecard["category"] == "Equity"].nlargest(5, "fund_score")
    nav = trading_nav(frames["nav"])
    end = nav["date"].max()
    start_candidates = nav.loc[nav["date"] <= end - pd.DateOffset(years=3), "date"]
    start = start_candidates.max()
    window = nav[nav["date"] >= start]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for index, (_, row) in enumerate(equity.iterrows()):
        series = window[window["amfi_code"] == row["amfi_code"]].sort_values("date")
        base = series["nav"].iloc[0]
        ax.plot(series["date"], series["nav"] / base * 100, label=_short_name(row["scheme_name"]), color=PALETTE[index], linewidth=2)
    bench = frames["benchmarks"]
    for name, color, label in (("NIFTY50", "#111111", "Nifty 50"), ("NIFTY100", "#7A7A7A", "Nifty 100")):
        series = bench[(bench["index_name"] == name) & (bench["index_date"] >= start)].sort_values("index_date")
        ax.plot(series["index_date"], series["close_value"] / series["close_value"].iloc[0] * 100, label=label, color=color, linewidth=2.2, linestyle="--")
    ax.set_title("Top 5 equity funds by score versus Nifty 50 and Nifty 100 (3 years, growth of 100)")
    ax.set_ylabel("Growth of 100")
    ax.legend(fontsize=8, loc="upper left")
    _save(fig, "benchmark_comparison.png")
    return equity


def plot_rolling_sharpe(frames: dict[str, pd.DataFrame]) -> None:
    returns = add_daily_returns(trading_nav(frames["nav"]))
    names = frames["funds"].set_index("amfi_code")["scheme_name"].map(_short_name)
    fig = go.Figure()
    static, ax = plt.subplots(figsize=(11, 5.2))
    for index, code in enumerate(ROLLING_SHARPE_CODES):
        series = returns.loc[returns["amfi_code"] == code].sort_values("date")
        rolled = rolling_sharpe(series.set_index("date")["daily_return"])
        fig.add_trace(go.Scatter(x=rolled.index, y=rolled, name=names.get(code, str(code)), line={"color": PALETTE[index], "width": 2}))
        ax.plot(rolled.index, rolled, label=names.get(code, str(code)), color=PALETTE[index], linewidth=1.6)
    fig.update_layout(
        title="90-day rolling Sharpe (mean / std x sqrt(252))",
        template="plotly_white",
        height=500,
        yaxis_title="Rolling Sharpe",
        legend={"orientation": "h"},
    )
    fig.write_html(CHART_DIR / "rolling_sharpe_chart.html", include_plotlyjs="cdn")
    ax.axhline(0, color="#999999", linewidth=0.8)
    ax.set_title("90-day rolling Sharpe for five large-cap schemes")
    ax.legend(fontsize=8)
    _save(static, "rolling_sharpe_chart.png")


def plot_distribution(frames: dict[str, pd.DataFrame]) -> None:
    returns = add_daily_returns(trading_nav(frames["nav"]))
    sample = returns["daily_return"].dropna() * 100
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.hist(sample.clip(-6, 6), bins=80, color=TEAL, edgecolor="white")
    ax.set_title("Daily returns, all schemes (clipped to +/- 6% for display)")
    ax.set_xlabel("Daily return (%)")
    ax.set_ylabel("Observations")
    _save(fig, "daily_return_distribution.png")


def plot_scorecard(scorecard: pd.DataFrame) -> None:
    equity = scorecard[scorecard["category"] == "Equity"].nlargest(15, "fund_score").sort_values("fund_score")
    fig, ax = plt.subplots(figsize=(9, 6.5))
    ax.barh(equity["scheme_name"].map(_short_name), equity["fund_score"], color=NAVY)
    ax.set_xlabel("Fund score (0-100)")
    ax.set_title("Top 15 equity funds by composite score")
    _save(fig, "fund_scorecard_top15.png")

    fig, ax = plt.subplots(figsize=(8, 6))
    categories = scorecard["category"].unique()
    for index, category in enumerate(categories):
        part = scorecard[scorecard["category"] == category]
        ax.scatter(part["ann_vol_pct"], part["cagr_3yr_pct"], s=np.sqrt(part["aum_crore"].clip(lower=1)) / 2, alpha=0.8, label=category, color=PALETTE[index])
    ax.set_xlabel("Annualised volatility (%)")
    ax.set_ylabel("3-year CAGR (%)")
    ax.set_title("Return versus risk (bubble size scales with scheme AUM)")
    ax.legend()
    _save(fig, "return_vs_risk.png")


def plot_var(scorecard: pd.DataFrame) -> None:
    worst = scorecard.nsmallest(15, "var_95_daily_pct").sort_values("var_95_daily_pct")
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(worst["scheme_name"].map(_short_name), worst["var_95_daily_pct"], color="#B23A48")
    ax.set_xlabel("Historical 95% VaR (daily %)")
    ax.set_title("Widest daily losses: 15 schemes with the most negative VaR")
    _save(fig, "var_95_by_fund.png")


def plot_drawdown(scorecard: pd.DataFrame) -> None:
    worst = scorecard.nsmallest(15, "max_drawdown_pct").sort_values("max_drawdown_pct", ascending=False)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(worst["scheme_name"].map(_short_name), worst["max_drawdown_pct"], color="#3D5A80")
    ax.set_xlabel("Maximum drawdown (%)")
    ax.set_title("Deepest maximum drawdowns")
    _save(fig, "max_drawdown.png")


def plot_cohorts(cohorts: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar(cohorts["cohort_year"].astype(str), cohorts["total_invested_crore"], color=TEAL)
    ax.set_title("Amount invested by first-transaction cohort (crore)")
    ax.set_ylabel("SIP + lumpsum (Rs crore)")
    _save(fig, "cohort_investment.png")


def plot_hhi(hhi: pd.DataFrame) -> None:
    equity = hhi[hhi["category"] == "Equity"].sort_values("hhi", ascending=False).head(15)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(equity["scheme_name"].map(_short_name)[::-1], equity["hhi"][::-1], color="#6B4C9A")
    ax.set_xlabel("HHI (sum of squared weights)")
    ax.set_title("Most concentrated equity portfolios")
    _save(fig, "hhi_equity.png")


def build_all_charts(scorecard: pd.DataFrame, cohorts: pd.DataFrame, hhi: pd.DataFrame) -> None:
    """Write every PNG and Plotly HTML chart used by the notebooks and the report."""
    frames = load_processed()
    plot_nav_trends(frames, scorecard)
    plot_aum(frames)
    plot_sip(frames)
    plot_category_heatmap(frames)
    plot_demographics(frames)
    plot_folios(frames)
    plot_correlation(frames)
    plot_sector_donut(frames)
    plot_benchmark(frames, scorecard)
    plot_rolling_sharpe(frames)
    plot_distribution(frames)
    plot_scorecard(scorecard)
    plot_var(scorecard)
    plot_drawdown(scorecard)
    plot_cohorts(cohorts)
    plot_hhi(hhi)
    plot_extra(frames)


def plot_extra(frames: dict[str, pd.DataFrame]) -> None:
    """Folio mix, SIP accounts, expense ratio by plan, and monthly transaction volume."""
    folios = frames["folios"].copy()
    folios["month_start"] = pd.to_datetime(folios["month_start"])
    fig, ax = plt.subplots(figsize=(10, 4.6))
    parts = ["equity", "debt", "hybrid", "others"]
    ax.stackplot(folios["month_start"], *[folios[f"{p}_folios_crore"] for p in parts], labels=parts, colors=PALETTE[:4])
    ax.legend(loc="upper left")
    ax.set_title("Folio mix (crore)")
    _save(fig, "folio_mix.png")

    sip = frames["sip"]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(pd.to_datetime(sip["month_start"]), sip["active_sip_accounts_crore"], color=NAVY, linewidth=2)
    ax.set_title("Active SIP accounts (crore)")
    _save(fig, "sip_accounts.png")

    fig, ax = plt.subplots(figsize=(7, 4.6))
    sns.boxplot(data=frames["funds"], x="plan", y="expense_ratio_pct", color=TEAL, ax=ax)
    ax.set_title("Expense ratio by plan (%)")
    _save(fig, "expense_by_plan.png")

    tx = frames["transactions"]
    monthly = tx.groupby(pd.to_datetime(tx["txn_date"]).dt.to_period("M").dt.to_timestamp()).size()
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(monthly.index, monthly.values, color=TEAL, linewidth=2)
    ax.set_title("Investor transactions per month")
    _save(fig, "monthly_transactions.png")
