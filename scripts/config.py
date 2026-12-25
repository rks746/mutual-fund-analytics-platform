"""Project paths and constants. All file locations resolve from the repo root."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DB_DIR = DATA_DIR / "db"
DB_PATH = DB_DIR / "bluestock_mf.db"

SQL_DIR = ROOT / "sql"
NOTEBOOK_DIR = ROOT / "notebooks"
DASHBOARD_DIR = ROOT / "dashboard"
REPORT_DIR = ROOT / "reports"
CHART_DIR = REPORT_DIR / "charts"
ASSET_DIR = REPORT_DIR / "assets"

TRADING_DAYS = 252
RISK_FREE_RATE = 0.065  # annual, RBI repo-rate proxy
EXPENSE_MIN_PCT = 0.1
EXPENSE_MAX_PCT = 2.5

# Canonical names for the ten provided datasets. Hashed download names are copied here.
CANONICAL_RAW = {
    "fund_master": "01_fund_master.csv",
    "nav_history": "02_nav_history.csv",
    "aum_by_fund_house": "03_aum_by_fund_house.csv",
    "monthly_sip_inflows": "04_monthly_sip_inflows.csv",
    "category_inflows": "05_category_inflows.csv",
    "industry_folio_count": "06_industry_folio_count.csv",
    "scheme_performance": "07_scheme_performance.csv",
    "investor_transactions": "08_investor_transactions.csv",
    "portfolio_holdings": "09_portfolio_holdings.csv",
    "benchmark_indices": "10_benchmark_indices.csv",
}

KEY_SCHEMES = {
    125497: "HDFC Top 100 Direct",
    119551: "SBI Bluechip",
    120503: "ICICI Bluechip",
    118632: "Nippon Large Cap",
    119092: "Axis Bluechip",
    120841: "Kotak Bluechip",
}

ROLLING_SHARPE_CODES = [125497, 119551, 120503, 118632, 120841]
CORR_CODES = [119551, 125497, 120503, 118632, 119598, 100033, 120843, 118635, 119120, 120507]

NAVY = "#0B1F3A"
TEAL = "#1F8A70"
GOLD = "#C4A35A"
CRIMSON = "#B23A48"
SLATE = "#5C6B7A"
PALETTE = [
    "#0B1F3A",
    "#1F8A70",
    "#C4A35A",
    "#B23A48",
    "#3D5A80",
    "#6B4C9A",
    "#E07A3D",
    "#2E8B8B",
    "#8C4A3A",
    "#4C6B8A",
]

KYC_VALUES = {"Verified", "Pending", "Rejected"}
TXN_MAP = {
    "sip": "SIP",
    "lumpsum": "Lumpsum",
    "lump sum": "Lumpsum",
    "lumpsum purchase": "Lumpsum",
    "redemption": "Redemption",
    "redeem": "Redemption",
}


def ensure_dirs() -> None:
    """Create the capstone folder layout."""
    for path in (
        RAW_DIR,
        PROCESSED_DIR,
        DB_DIR,
        SQL_DIR,
        NOTEBOOK_DIR,
        DASHBOARD_DIR,
        REPORT_DIR,
        CHART_DIR,
        ASSET_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
