"""Generate the data dictionary, dashboard previews, final PDF report and slide deck."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image as PILImage
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table

from scripts.config import CHART_DIR, DASHBOARD_DIR, DB_PATH, NAVY, PROCESSED_DIR, REPORT_DIR, TEAL

CAVEAT = (
    "Data caveat: daily returns of different schemes, and of schemes against the indices, are almost "
    "uncorrelated (median pairwise correlation near zero). The NAV series appear to be simulated "
    "independently, so beta, alpha, tracking error and correlation results demonstrate the method "
    "and must not be read as market evidence."
)

SOURCES = {
    "dim_fund": "01_fund_master.csv", "dim_date": "derived calendar", "fact_nav": "02_nav_history.csv",
    "fact_aum": "03_aum_by_fund_house.csv", "fact_sip_inflows": "04_monthly_sip_inflows.csv",
    "fact_category_inflows": "05_category_inflows.csv", "fact_folios": "06_industry_folio_count.csv",
    "fact_performance": "07_scheme_performance.csv", "fact_transactions": "08_investor_transactions.csv",
    "fact_holdings": "09_portfolio_holdings.csv", "fact_benchmark": "10_benchmark_indices.csv",
    "fact_computed_metrics": "computed by scripts/metrics.py",
}
MEANINGS = {
    "amfi_code": "AMFI scheme code (join key)", "nav": "Net asset value per unit, INR",
    "nav_date": "NAV calendar date", "was_filled": "1 if NAV was forward-filled",
    "is_trading_day": "1 if an exchange trading day", "amount_inr": "Transaction amount, INR",
    "aum_crore": "Assets under management, crore", "aum_lakh_crore": "Fund-house AUM, lakh crore",
    "expense_ratio_pct": "Annual expense ratio, percent", "fiscal_year": "Indian FY, ending year",
    "hhi": "Sum of squared holding weights", "fund_score": "Composite 0-100 score",
    "city_tier": "T30 (top 30 cities) or B30 (beyond)", "investor_id": "Investor identifier",
    "transaction_type": "SIP, Lumpsum or Redemption", "kyc_status": "Verified, Pending or Rejected",
}


def write_dictionary() -> None:
    """Document every column of every SQLite table."""
    lines = ["# Data dictionary", "", "Cleaned CSVs in data/processed share these column names "
             "(nav_history.csv uses `date` for `nav_date`).", ""]
    with sqlite3.connect(DB_PATH) as conn:
        for table, source in SOURCES.items():
            lines += [f"## {table}", "", f"Source: {source}", "",
                      "| Column | Type | Business definition |", "|---|---|---|"]
            for _, name, kind, *_ in conn.execute(f"PRAGMA table_info({table})"):
                meaning = MEANINGS.get(name) or name.replace("_", " ").replace("pct", "(percent)").capitalize()
                lines.append(f"| {name} | {kind} | {meaning} |")
            lines.append("")
    (REPORT_DIR / "data_dictionary.md").write_text("\n".join(lines), encoding="utf-8")


def _panel_page(number: int, title: str, panels: list[str]) -> None:
    """Compose existing charts into one dashboard-layout preview image."""
    fig, axes = plt.subplots(2, 2, figsize=(16, 9.6))
    fig.suptitle(f"{title}  (layout preview, not Power BI)", fontsize=16, color=NAVY)
    for ax in axes.flat:
        ax.axis("off")
    for ax, name in zip(axes.flat, panels):
        ax.imshow(PILImage.open(CHART_DIR / name))
    fig.tight_layout()
    fig.savefig(DASHBOARD_DIR / "previews" / f"page{number}.png", dpi=110)
    plt.close(fig)


def write_previews() -> None:
    """Four preview pages that follow the brief's dashboard layout."""
    (DASHBOARD_DIR / "previews").mkdir(parents=True, exist_ok=True)
    _panel_page(1, "Industry Overview", ["aum_growth_by_house.png", "sip_inflows.png", "folio_growth.png", "folio_mix.png"])
    _panel_page(2, "Fund Performance", ["return_vs_risk.png", "fund_scorecard_top15.png", "benchmark_comparison.png", "max_drawdown.png"])
    _panel_page(3, "Investor Analytics", ["sip_by_state.png", "age_distribution_pie.png", "sip_amount_by_age_box.png", "monthly_transactions.png"])
    _panel_page(4, "SIP and Market Trends", ["sip_inflows.png", "category_inflow_heatmap.png", "sip_accounts.png", "city_tier_pie.png"])


def _picture(name: Path, max_w: float = 470, max_h: float = 300) -> Image:
    width, height = PILImage.open(name).size
    scale = min(max_w / width, max_h / height)
    return Image(str(name), width=width * scale, height=height * scale)


def write_report(s: dict) -> None:
    """Write reports/Final_Report.pdf."""
    styles = getSampleStyleSheet()
    body, story = styles["BodyText"], []

    def section(title: str, *texts: str, charts: tuple = (), new_page: bool = True) -> None:
        if new_page and story:
            story.append(PageBreak())
        story.append(Paragraph(title, styles["Heading1"]))
        for text in texts:
            story.extend([Paragraph(text, body), Spacer(1, 7)])
        for chart in charts:
            path = chart if isinstance(chart, Path) else CHART_DIR / chart
            story.extend([_picture(path), Spacer(1, 10)])

    def table(frame: pd.DataFrame, widths: list[int]) -> None:
        cell = styles["BodyText"].clone("cell", fontSize=8, leading=10)
        rows = [list(frame.columns)] + [[Paragraph(str(v), cell) for v in r] for r in frame.values]
        story.append(Table(rows, colWidths=widths, repeatRows=1, style=[
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE6EF")),
            ("FONTSIZE", (0, 0), (-1, 0), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")]))

    eda, adv = s["eda_findings"], s["advanced_findings"]
    section("Mutual Fund Analytics: Final Report", "Bluestock Capstone Project I", "<b>Executive summary</b>",
            f"The project covers {s['sample_schemes']} schemes. Monthly SIP inflow reached {s['sip_peak_crore']:,.0f} crore "
            f"in {s['sip_peak_month']}; folios rose from {s['folios_start']} to {s['folios_end']} crore. The ten fund houses "
            f"hold {s['industry_aum_lakh_crore']} lakh crore, of which SBI holds {s['sbi_aum_lakh_crore']}. "
            f"The highest-scoring equity scheme is {s['top_equity_scheme']} ({s['top_equity_score']} of 100).", CAVEAT)
    section("Data sources", "Ten CSV files were provided. Live NAV can be fetched from mfapi.in; on that service some "
            "codes in the brief belong to different schemes, so live extracts are kept separate from the warehouse.")
    table(pd.DataFrame([(v, k) for k, v in SOURCES.items() if v[0] in "01"], columns=["File", "Warehouse table"]), [250, 200])
    section("ETL design", "Raw files are profiled, cleaned with pandas, written to data/processed and loaded into a SQLite "
            "star schema (dim_fund, dim_date and fact tables).",
            "NAV is forward-filled to a daily calendar and flagged; return calculations use trading days only, so filled "
            "days do not dilute volatility. Transactions are validated for type, amount, date and KYC status.",
            "All 40 AMFI codes in the fund master are present in NAV history.")
    groups = [("Market and industry", ["nav_trends.png", "aum_growth_by_house.png"], [eda[6], eda[1]]),
              ("SIP and folios", ["sip_inflows.png", "folio_growth.png"], [eda[0], eda[2]]),
              ("Category flows and sectors", ["category_inflow_heatmap.png", "sector_allocation_donut.png"], [eda[5], eda[8]]),
              ("Investor demographics", ["age_distribution_pie.png", "sip_amount_by_age_box.png"], [eda[4]]),
              ("Geography", ["sip_by_state.png", "city_tier_pie.png"], [eda[3]]),
              ("Returns and correlation", ["return_correlation_heatmap.png", "daily_return_distribution.png"], [eda[7], eda[9]])]
    for title, charts, texts in groups:
        section(f"EDA: {title}", *texts, charts=tuple(charts))
    section("Performance analysis", "Sharpe and Sortino use a 6.5% risk-free rate and 252 days. Alpha and beta come from an "
            "OLS regression on Nifty 100. The score weights 3-year CAGR 30%, Sharpe 25%, alpha 20%, expense 15% and drawdown 10%.")
    top = pd.DataFrame(s["top_equity"])[["scheme_name", "cagr_3yr_pct", "sharpe_ratio", "max_drawdown_pct", "fund_score"]]
    top.columns = ["Scheme", "3y CAGR %", "Sharpe", "Max DD %", "Score"]
    table(top, [240, 60, 50, 60, 50])
    story.append(_picture(CHART_DIR / "fund_scorecard_top15.png"))
    section("Performance: benchmark and risk", charts=("benchmark_comparison.png", "return_vs_risk.png"))
    section("Risk metrics", adv[0], adv[1], charts=("var_95_by_fund.png", "rolling_sharpe_chart.png"))
    section("Investor behaviour and concentration", adv[2], adv[3], adv[4], charts=("cohort_investment.png", "hhi_equity.png"))
    section("Dashboard layout previews", "These are Python-rendered previews of the four planned pages. They are not "
            "screenshots of a Power BI file; replace them once the .pbix is built.",
            charts=(DASHBOARD_DIR / "previews/page1.png", DASHBOARD_DIR / "previews/page2.png"))
    section("Dashboard layout previews (continued)",
            charts=(DASHBOARD_DIR / "previews/page3.png", DASHBOARD_DIR / "previews/page4.png"))
    section("Limitations", CAVEAT,
            f"The NAV file spans about {s['full_period_years']} years, so 5-year CAGR cannot be computed and is left blank.",
            "The data has no exchange holidays, so a 252-day year slightly overstates annualised CAGR.",
            "Category inflows cover April 2024 to March 2025 only. Fund-house AUM totals cover ten houses, not the whole industry, "
            "so they differ from the 81 lakh crore and 1,908 schemes quoted in the brief.",
            f"{s['at_risk_sip_pct']}% of eligible investors are flagged at-risk; irregular transaction dates in the sample "
            "make the 35-day rule of limited use.")
    section("Recommendations",
            "Compare funds on risk-adjusted return and expense ratio together, and within the same category.",
            f"Prefer Direct plans where advice is not needed: average expense is {s['direct_expense_pct']}% against "
            f"{s['regular_expense_pct']}% for Regular.",
            "Obtain real NAV history (with verified AMFI codes) before using alpha, beta or correlation for decisions.",
            "Track SIP continuity from mandate records, which show missed instalments directly.", new_page=False)
    SimpleDocTemplate(str(REPORT_DIR / "Final_Report.pdf"), pagesize=A4).build(story)


def write_deck(s: dict) -> None:
    """Write the 12-slide presentation."""
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    navy, teal = RGBColor.from_string(NAVY[1:]), RGBColor.from_string(TEAL[1:])

    def slide(title: str, bullets: list[str] = (), charts: list[Path] = ()) -> None:
        page = deck.slides.add_slide(deck.slide_layouts[5])
        head = page.shapes.title
        head.left, head.top, head.width, head.height = Inches(0.6), Inches(0.3), Inches(12.1), Inches(0.9)
        head.text = title
        head.text_frame.paragraphs[0].font.size = Pt(30)
        head.text_frame.paragraphs[0].font.color.rgb = navy
        if bullets:
            height = 1.7 if charts else 5.3
            frame = page.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12.1), Inches(height)).text_frame
            frame.word_wrap = True
            for index, text in enumerate(bullets):
                para = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
                para.text = text
                para.font.size = Pt(16 if charts else 22)
                para.space_after = Pt(10)
                para.font.color.rgb = teal if index == 0 else navy
        top, max_h = (3.2, 3.9) if bullets else (1.5, 5.6)
        for index, path in enumerate(charts):
            width, height = PILImage.open(path).size
            max_w = 12.1 / len(charts) - 0.15
            scale = min(max_w / width, max_h / height)
            left = 0.6 + index * (12.1 / len(charts)) + (max_w - width * scale) / 2
            page.shapes.add_picture(str(path), Inches(left), Inches(top), Inches(width * scale), Inches(height * scale))

    c, p, eda, adv = CHART_DIR, DASHBOARD_DIR / "previews", s["eda_findings"], s["advanced_findings"]
    slide("Mutual Fund Analytics", ["Bluestock Capstone Project I", f"{s['sample_schemes']} schemes, ten datasets"])
    slide("Problem and objective", ["Turn raw mutual fund data into comparable, risk-aware insight",
          "Build a repeatable ETL and SQL warehouse", "Rank funds on return, risk and cost", "Describe investor behaviour"])
    slide("Data sources", ["Ten provided CSV files", "Fund master, NAV history, AUM, SIP and category flows, folios",
          "Scheme performance, investor transactions, holdings, benchmarks", "mfapi.in for live NAV (check scheme codes)"])
    slide("Architecture", ["Raw CSV → pandas cleaning → processed CSV", "SQLite star schema: dim_fund, dim_date, facts",
          "Python metrics and charts", "Power BI (to be built), PDF report, slides"])
    slide("EDA highlights: industry", [eda[0], eda[2]], [c / "sip_inflows.png", c / "folio_growth.png"])
    slide("EDA highlights: investors", [eda[3], eda[4]], [c / "sip_by_state.png", c / "age_distribution_pie.png"])
    slide("Performance: scorecard", [f"Top equity scheme: {s['top_equity_scheme']} ({s['top_equity_score']}/100)", adv[1]],
          [c / "fund_scorecard_top15.png"])
    slide("Performance: risk", [adv[0], "Alpha and beta are not meaningful on this data (see key findings)"],
          [c / "benchmark_comparison.png", c / "var_95_by_fund.png"])
    slide("Dashboard preview: industry and funds", charts=[p / "page1.png", p / "page2.png"])
    slide("Dashboard preview: investors and trends", charts=[p / "page3.png", p / "page4.png"])
    slide("Key findings", [f"SIP inflow peaked at {s['sip_peak_crore']:,.0f} crore", f"T30 cities: {s['t30_sip_share_pct']}% of SIP rupees",
          f"Direct plans cost {s['direct_expense_pct']}% against {s['regular_expense_pct']}%",
          f"Worst drawdown: {s['worst_drawdown_scheme']} ({s['worst_drawdown_pct']}%)",
          "NAV series look simulated: treat alpha, beta and correlation as method only"])
    slide("Thank you", ["Questions?"])
    deck.save(REPORT_DIR / "Bluestock_MF_Presentation.pptx")


def main() -> None:
    """Build every document from the pipeline outputs."""
    summary = json.loads((REPORT_DIR / "analytics_summary.json").read_text(encoding="utf-8"))
    write_dictionary()
    write_previews()
    write_report(summary)
    write_deck(summary)


if __name__ == "__main__":
    main()
