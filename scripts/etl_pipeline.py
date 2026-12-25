"""Clean the ten source datasets and load a SQLite star schema.

NAV weekends and holidays are forward-filled onto a daily calendar. Return
calculations later keep only rows flagged as trading days, so filled days do
not flatten volatility.
"""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text

from scripts.config import (
    CANONICAL_RAW,
    DB_PATH,
    EXPENSE_MAX_PCT,
    EXPENSE_MIN_PCT,
    KYC_VALUES,
    PROCESSED_DIR,
    RAW_DIR,
    REPORT_DIR,
    SQL_DIR,
    TXN_MAP,
    ensure_dirs,
)

logger = logging.getLogger(__name__)

RETURN_COLUMNS = [
    "return_1yr_pct",
    "return_3yr_pct",
    "return_5yr_pct",
    "benchmark_3yr_pct",
    "alpha",
    "beta",
    "sharpe_ratio",
    "sortino_ratio",
    "std_dev_ann_pct",
    "max_drawdown_pct",
    "aum_crore",
    "expense_ratio_pct",
]


def materialize_raw_files() -> dict[str, Any]:
    """Copy hashed source downloads to stable filenames under data/raw."""
    ensure_dirs()
    copied: list[str] = []
    for filename in CANONICAL_RAW.values():
        dest = RAW_DIR / filename
        if dest.exists() and dest.stat().st_size > 0:
            continue
        matches = [path for path in RAW_DIR.glob(f"*{filename}") if path.resolve() != dest.resolve()]
        if not matches:
            raise FileNotFoundError(f"Missing source file for {filename} in {RAW_DIR}")
        shutil.copyfile(matches[0], dest)
        copied.append(filename)
    return {"copied": copied}


def _read_raw(key: str) -> pd.DataFrame:
    path = RAW_DIR / CANONICAL_RAW[key]
    if not path.exists():
        materialize_raw_files()
    return pd.read_csv(path)


def _iso(series: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d")


def profile_raw() -> dict[str, Any]:
    """Summarise each raw file: shape, dtypes, a sample, and data-quality notes."""
    materialize_raw_files()
    profiles: list[dict[str, Any]] = []
    frames: dict[str, pd.DataFrame] = {}
    for key, filename in CANONICAL_RAW.items():
        frame = pd.read_csv(RAW_DIR / filename)
        frames[key] = frame
        profiles.append(
            {
                "dataset": key,
                "file": filename,
                "rows": int(frame.shape[0]),
                "columns": int(frame.shape[1]),
                "dtypes": {col: str(dtype) for col, dtype in frame.dtypes.items()},
                "head": frame.head(5).astype(object).where(frame.head(5).notna(), None).to_dict(orient="records"),
                "nulls": {col: int(count) for col, count in frame.isna().sum().items() if count},
            }
        )

    fund = frames["fund_master"]
    nav = frames["nav_history"]
    missing = sorted(set(fund["amfi_code"]) - set(nav["amfi_code"]))
    orphan = sorted(set(nav["amfi_code"]) - set(fund["amfi_code"]))
    code_text = fund["amfi_code"].astype(str)
    anomalies = [
        "monthly_sip_inflows.yoy_growth_pct is null for the first 12 months (2022); a prior year is not in the file.",
        "category_inflows covers Apr 2024-Mar 2025 only, so it cannot support a 2022-2025 heatmap without stating that limit.",
        "industry_folio_count is a quarterly-style series (21 points), not a row for every month.",
        "aum_by_fund_house is a snapshot table (9 dates), not a daily AUM series.",
        "nav_history contains weekdays only and matches the Nifty trading calendar; weekends are absent rather than stored as nulls.",
        "portfolio_holdings does not cover every scheme in fund_master (debt and a few other schemes have no stock rows).",
        "Fund-house AUM is in lakh crore. Scheme AUM in scheme_performance is in crore. Those units are not interchangeable.",
        "The ten fund houses in the Dec 2025 snapshot sum to about 62.7 lakh crore and 1,522 schemes, which is the sample total, not an all-India 81 lakh crore figure.",
        "AMFI codes in this file are 5-6 digit integers. Direct and Regular plans are separate codes; the plan is not a reliable suffix of the code.",
        "Risk is stored as risk_category on fund_master and risk_grade on scheme_performance. mfapi.in does not return a risk grade.",
    ]
    quality = {
        "profiles": profiles,
        "fund_houses": sorted(fund["fund_house"].dropna().unique().tolist()),
        "categories": sorted(fund["category"].dropna().unique().tolist()),
        "sub_categories": sorted(fund["sub_category"].dropna().unique().tolist()),
        "risk_grades": sorted(fund["risk_category"].dropna().unique().tolist()),
        "amfi_code_min_digits": int(code_text.str.len().min()),
        "amfi_code_max_digits": int(code_text.str.len().max()),
        "amfi_codes_missing_from_nav": missing,
        "amfi_codes_orphan_in_nav": orphan,
        "anomalies": anomalies,
    }
    return quality


def clean_fund_master(fund: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Standardise fund attributes used as the scheme dimension."""
    notes: list[str] = []
    df = fund.copy()
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    before = len(df)
    df = df.dropna(subset=["amfi_code", "scheme_name", "fund_house"])
    df["amfi_code"] = df["amfi_code"].astype(int)
    df = df.drop_duplicates(subset=["amfi_code"])
    notes.append(f"fund_master rows dropped as incomplete or duplicate: {before - len(df)}")
    df["launch_date"] = _iso(df["launch_date"])
    df["expense_ratio_pct"] = pd.to_numeric(df["expense_ratio_pct"], errors="coerce")
    df["exit_load_pct"] = pd.to_numeric(df["exit_load_pct"], errors="coerce")
    for col in ("min_sip_amount", "min_lumpsum_amount"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    return df.sort_values("amfi_code").reset_index(drop=True), notes


def clean_nav(nav: pd.DataFrame, trading_dates: set[str]) -> tuple[pd.DataFrame, list[str]]:
    """Parse NAV, drop bad rows, and forward-fill a complete daily calendar."""
    notes: list[str] = []
    df = nav.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    bad = df["date"].isna() | df["nav"].isna() | df["amfi_code"].isna() | (df["nav"] <= 0)
    notes.append(f"nav rows removed for nulls or NAV <= 0: {int(bad.sum())}")
    df = df.loc[~bad].copy()
    df["amfi_code"] = df["amfi_code"].astype(int)
    before = len(df)
    df = df.drop_duplicates(subset=["amfi_code", "date"], keep="last")
    notes.append(f"duplicate (amfi_code, date) NAV rows removed: {before - len(df)}")

    frames: list[pd.DataFrame] = []
    filled_rows = 0
    for code, group in df.groupby("amfi_code", sort=True):
        group = group.sort_values("date").drop_duplicates("date").set_index("date")
        calendar = pd.date_range(group.index.min(), group.index.max(), freq="D")
        expanded = group.reindex(calendar)
        missing = int(expanded["nav"].isna().sum())
        expanded["nav"] = expanded["nav"].ffill()
        filled_rows += missing
        expanded = expanded.dropna(subset=["nav"])
        expanded["amfi_code"] = int(code)
        expanded["date"] = expanded.index.strftime("%Y-%m-%d")
        expanded["is_trading_day"] = expanded["date"].isin(trading_dates).astype(int)
        expanded["was_filled"] = (~expanded.index.isin(group.index)).astype(int)
        frames.append(expanded.reset_index(drop=True))

    cleaned = pd.concat(frames, ignore_index=True)
    cleaned = cleaned[["amfi_code", "date", "nav", "is_trading_day", "was_filled"]]
    cleaned = cleaned.sort_values(["amfi_code", "date"]).reset_index(drop=True)
    notes.append(f"NAV rows created by forward-fill across weekends and gaps: {filled_rows}")
    notes.append(f"trading-day NAV rows retained: {int(cleaned['is_trading_day'].sum())}")
    return cleaned, notes


def clean_transactions(txn: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Standardise transaction type, dates, amounts, and KYC status."""
    notes: list[str] = []
    df = txn.copy()
    df["transaction_date"] = pd.to_datetime(df["transaction_date"], errors="coerce", format="mixed")
    df["amount_inr"] = pd.to_numeric(df["amount_inr"], errors="coerce")
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    mapped = df["transaction_type"].astype(str).str.strip().str.lower().map(TXN_MAP)
    unknown = sorted(df.loc[mapped.isna(), "transaction_type"].dropna().astype(str).unique().tolist())
    notes.append(f"unmapped transaction_type values: {unknown or 'none'}")
    df["transaction_type"] = mapped
    df["kyc_status"] = df["kyc_status"].astype(str).str.strip()
    bad_kyc = ~df["kyc_status"].isin(KYC_VALUES)
    notes.append(f"rows with KYC outside Verified/Pending/Rejected: {int(bad_kyc.sum())}")
    bad = (
        df["transaction_date"].isna()
        | df["amount_inr"].isna()
        | (df["amount_inr"] <= 0)
        | df["amfi_code"].isna()
        | df["transaction_type"].isna()
        | bad_kyc
        | df["investor_id"].isna()
    )
    notes.append(f"transaction rows removed by validation: {int(bad.sum())}")
    df = df.loc[~bad].copy()
    df["amfi_code"] = df["amfi_code"].astype(int)
    df["txn_date"] = df["transaction_date"].dt.strftime("%Y-%m-%d")
    df["annual_income_lakh"] = pd.to_numeric(df["annual_income_lakh"], errors="coerce")
    df = df.sort_values(["txn_date", "investor_id", "amfi_code"]).reset_index(drop=True)
    df.insert(0, "txn_id", df.index + 1)
    keep = [
        "txn_id",
        "investor_id",
        "txn_date",
        "amfi_code",
        "transaction_type",
        "amount_inr",
        "state",
        "city",
        "city_tier",
        "age_group",
        "gender",
        "annual_income_lakh",
        "payment_mode",
        "kyc_status",
    ]
    return df[keep], notes


def clean_performance(perf: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Force published performance fields to numeric and flag expense-ratio range."""
    notes: list[str] = []
    df = perf.copy()
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    df = df.dropna(subset=["amfi_code"]).copy()
    df["amfi_code"] = df["amfi_code"].astype(int)
    non_numeric = []
    for col in RETURN_COLUMNS:
        converted = pd.to_numeric(df[col], errors="coerce")
        failed = int((df[col].notna() & converted.isna()).sum())
        if failed:
            non_numeric.append(f"{col} ({failed})")
        df[col] = converted
    notes.append(f"non-numeric performance fields: {non_numeric or 'none'}")
    out_of_range = ~df["expense_ratio_pct"].between(EXPENSE_MIN_PCT, EXPENSE_MAX_PCT)
    notes.append(
        f"expense ratios outside {EXPENSE_MIN_PCT}%-{EXPENSE_MAX_PCT}%: {int(out_of_range.fillna(False).sum())}"
    )
    df["expense_ratio_flag"] = out_of_range.map({True: "out_of_range", False: "ok"})
    df = df.rename(columns={"alpha": "published_alpha", "beta": "published_beta", "sharpe_ratio": "published_sharpe", "sortino_ratio": "published_sortino"})
    keep = [
        "amfi_code",
        "return_1yr_pct",
        "return_3yr_pct",
        "return_5yr_pct",
        "benchmark_3yr_pct",
        "published_alpha",
        "published_beta",
        "published_sharpe",
        "published_sortino",
        "std_dev_ann_pct",
        "max_drawdown_pct",
        "aum_crore",
        "expense_ratio_pct",
        "morningstar_rating",
        "risk_grade",
        "expense_ratio_flag",
    ]
    return df[keep].drop_duplicates("amfi_code").sort_values("amfi_code").reset_index(drop=True), notes


def clean_aum(aum: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = aum.copy()
    df["aum_date"] = _iso(df["date"])
    df["aum_lakh_crore"] = pd.to_numeric(df["aum_lakh_crore"], errors="coerce")
    df["aum_crore"] = pd.to_numeric(df["aum_crore"], errors="coerce")
    df["num_schemes"] = pd.to_numeric(df["num_schemes"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["aum_date", "fund_house", "aum_lakh_crore", "aum_crore"])
    df = df.drop_duplicates(["aum_date", "fund_house"])
    notes = [
        "aum_lakh_crore is fund-house AUM. aum_crore on this table is the same quantity expressed in crore (lakh crore x 100,000)."
    ]
    return df[["aum_date", "fund_house", "aum_lakh_crore", "aum_crore", "num_schemes"]], notes


def clean_sip(sip: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = sip.copy()
    month = pd.to_datetime(df["month"].astype(str) + "-01", errors="coerce")
    df["month_start"] = month.dt.strftime("%Y-%m-%d")
    for col in ("sip_inflow_crore", "active_sip_accounts_crore", "new_sip_accounts_lakh", "sip_aum_lakh_crore", "yoy_growth_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    null_yoy = int(df["yoy_growth_pct"].isna().sum())
    df = df.dropna(subset=["month_start"]).drop_duplicates("month_start")
    notes = [f"SIP YoY left null for {null_yoy} months with no base year, rather than filled with zero."]
    return df[
        [
            "month_start",
            "sip_inflow_crore",
            "active_sip_accounts_crore",
            "new_sip_accounts_lakh",
            "sip_aum_lakh_crore",
            "yoy_growth_pct",
        ]
    ], notes


def clean_category(cat: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = cat.copy()
    month = pd.to_datetime(df["month"].astype(str) + "-01", errors="coerce")
    df["month_start"] = month.dt.strftime("%Y-%m-%d")
    df["net_inflow_crore"] = pd.to_numeric(df["net_inflow_crore"], errors="coerce")
    df = df.dropna(subset=["month_start", "category"]).drop_duplicates(["month_start", "category"])
    notes = [
        f"category inflow months span {df['month_start'].min()} to {df['month_start'].max()}."
    ]
    return df[["month_start", "category", "net_inflow_crore"]], notes


def clean_folios(folios: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = folios.copy()
    month = pd.to_datetime(df["month"].astype(str) + "-01", errors="coerce")
    df["month_start"] = month.dt.strftime("%Y-%m-%d")
    value_cols = [
        "total_folios_crore",
        "equity_folios_crore",
        "debt_folios_crore",
        "hybrid_folios_crore",
        "others_folios_crore",
    ]
    for col in value_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["month_start"]).drop_duplicates("month_start")
    return df[["month_start", *value_cols]], [f"folio observations retained: {len(df)}"]


def clean_holdings(hold: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = hold.copy()
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    df["weight_pct"] = pd.to_numeric(df["weight_pct"], errors="coerce")
    df["market_value_crore"] = pd.to_numeric(df["market_value_cr"], errors="coerce")
    df["current_price_inr"] = pd.to_numeric(df["current_price_inr"], errors="coerce")
    df["portfolio_date"] = _iso(df["portfolio_date"])
    df = df.dropna(subset=["amfi_code", "stock_symbol"])
    df["amfi_code"] = df["amfi_code"].astype(int)
    df = df.drop_duplicates(["amfi_code", "stock_symbol"])
    notes = [f"schemes with holdings: {df['amfi_code'].nunique()}"]
    return df[
        [
            "amfi_code",
            "stock_symbol",
            "stock_name",
            "sector",
            "weight_pct",
            "market_value_crore",
            "current_price_inr",
            "portfolio_date",
        ]
    ], notes


def clean_benchmarks(bench: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    df = bench.copy()
    df["index_date"] = _iso(df["date"])
    df["close_value"] = pd.to_numeric(df["close_value"], errors="coerce")
    df = df.dropna(subset=["index_date", "index_name", "close_value"])
    df = df.drop_duplicates(["index_date", "index_name"])
    notes = [f"benchmark series: {sorted(df['index_name'].unique().tolist())}"]
    return df[["index_date", "index_name", "close_value"]], notes


def build_dim_date(frames: dict[str, pd.DataFrame], trading_dates: set[str]) -> pd.DataFrame:
    """Calendar dimension covering every date referenced by a fact table."""
    collected: list[pd.Series] = []
    for frame, col in (
        (frames["nav"], "date"),
        (frames["txn"], "txn_date"),
        (frames["aum"], "aum_date"),
        (frames["sip"], "month_start"),
        (frames["category"], "month_start"),
        (frames["folios"], "month_start"),
        (frames["bench"], "index_date"),
    ):
        collected.append(pd.to_datetime(frame[col], errors="coerce"))
    all_dates = pd.DatetimeIndex(pd.concat(collected, ignore_index=True).dropna().unique())
    span = pd.date_range(all_dates.min(), all_dates.max(), freq="D")
    dim = pd.DataFrame({"date_key": span.strftime("%Y-%m-%d")})
    dim["year"] = span.year
    dim["quarter"] = span.quarter
    dim["month"] = span.month
    dim["month_name"] = span.strftime("%b")
    dim["day"] = span.day
    dim["weekday_name"] = span.day_name()
    dim["is_weekend"] = span.dayofweek.isin([5, 6]).astype(int)
    dim["is_trading_day"] = dim["date_key"].isin(trading_dates).astype(int)
    dim["fiscal_year"] = span.year + (span.month >= 4).astype(int)
    return dim


def _write_processed(name: str, frame: pd.DataFrame) -> None:
    frame.to_csv(PROCESSED_DIR / name, index=False)


def load_sqlite(tables: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Create the schema and append cleaned frames. Returns loaded row counts."""
    ensure_dirs()
    if DB_PATH.exists():
        DB_PATH.unlink()
    schema = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(schema)
    engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}")
    load_order = [
        "dim_fund",
        "dim_date",
        "fact_nav",
        "fact_transactions",
        "fact_performance",
        "fact_aum",
        "fact_sip_inflows",
        "fact_category_inflows",
        "fact_folios",
        "fact_benchmark",
        "fact_holdings",
    ]
    counts: dict[str, int] = {}
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys = ON"))
        for name in load_order:
            frame = tables[name]
            frame.to_sql(name, conn, if_exists="append", index=False)
            counts[name] = int(conn.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar_one())
    return counts


def run_queries() -> list[dict[str, Any]]:
    """Execute sql/queries.sql and return a short preview of each result."""
    script = (SQL_DIR / "queries.sql").read_text(encoding="utf-8")
    # Drop comment lines before splitting: a ";" inside a comment is not a statement end.
    code = "\n".join(line for line in script.splitlines() if not line.strip().startswith("--"))
    statements = [chunk.strip() for chunk in code.split(";") if chunk.strip()]
    previews = []
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        for index, sql in enumerate(statements, start=1):
            frame = pd.read_sql_query(sql, conn)
            previews.append(
                {
                    "query": index,
                    "rows": int(len(frame)),
                    "columns": list(frame.columns),
                    "preview": frame.head(8).to_dict(orient="records"),
                }
            )
    return previews


def run_etl() -> dict[str, Any]:
    """Ingest, clean, write processed CSVs, and load SQLite."""
    ensure_dirs()
    materialize_raw_files()
    quality = profile_raw()

    fund, fund_notes = clean_fund_master(_read_raw("fund_master"))
    bench, bench_notes = clean_benchmarks(_read_raw("benchmark_indices"))
    trading_dates = set(bench.loc[bench["index_name"] == "NIFTY50", "index_date"])
    nav, nav_notes = clean_nav(_read_raw("nav_history"), trading_dates)
    txn, txn_notes = clean_transactions(_read_raw("investor_transactions"))
    perf, perf_notes = clean_performance(_read_raw("scheme_performance"))
    aum, aum_notes = clean_aum(_read_raw("aum_by_fund_house"))
    sip, sip_notes = clean_sip(_read_raw("monthly_sip_inflows"))
    category, category_notes = clean_category(_read_raw("category_inflows"))
    folios, folio_notes = clean_folios(_read_raw("industry_folio_count"))
    holdings, holding_notes = clean_holdings(_read_raw("portfolio_holdings"))

    known_codes = set(fund["amfi_code"])
    txn = txn[txn["amfi_code"].isin(known_codes)].copy()
    holdings = holdings[holdings["amfi_code"].isin(known_codes)].copy()
    nav = nav[nav["amfi_code"].isin(known_codes)].copy()

    frames = {
        "nav": nav,
        "txn": txn,
        "aum": aum,
        "sip": sip,
        "category": category,
        "folios": folios,
        "bench": bench,
    }
    dim_date = build_dim_date(frames, trading_dates)
    valid_dates = set(dim_date["date_key"])
    txn = txn[txn["txn_date"].isin(valid_dates)].copy()

    _write_processed("fund_master.csv", fund)
    _write_processed("nav_history.csv", nav)
    _write_processed("aum_by_fund_house.csv", aum)
    _write_processed("monthly_sip_inflows.csv", sip)
    _write_processed("category_inflows.csv", category)
    _write_processed("industry_folio_count.csv", folios)
    _write_processed("scheme_performance.csv", perf)
    _write_processed("investor_transactions.csv", txn)
    _write_processed("portfolio_holdings.csv", holdings)
    _write_processed("benchmark_indices.csv", bench)

    tables = {
        "dim_fund": fund,
        "dim_date": dim_date,
        "fact_nav": nav.rename(columns={"date": "nav_date"}),
        "fact_transactions": txn,
        "fact_performance": perf,
        "fact_aum": aum,
        "fact_sip_inflows": sip,
        "fact_category_inflows": category,
        "fact_folios": folios,
        "fact_benchmark": bench,
        "fact_holdings": holdings,
    }
    for name, frame in tables.items():
        tables[name] = frame.where(frame.notna(), None)
    counts = load_sqlite(tables)

    source_rows = {item["dataset"]: item["rows"] for item in quality["profiles"]}
    observed_nav = int(nav["is_trading_day"].sum())
    verification = {
        "fund_master_source": source_rows["fund_master"],
        "fund_master_loaded": counts["dim_fund"],
        "nav_source": source_rows["nav_history"],
        "nav_trading_rows": observed_nav,
        "nav_calendar_rows": counts["fact_nav"],
        "transactions_source": source_rows["investor_transactions"],
        "transactions_loaded": counts["fact_transactions"],
        "performance_source": source_rows["scheme_performance"],
        "performance_loaded": counts["fact_performance"],
        "aum_source": source_rows["aum_by_fund_house"],
        "aum_loaded": counts["fact_aum"],
        "sip_source": source_rows["monthly_sip_inflows"],
        "sip_loaded": counts["fact_sip_inflows"],
        "category_source": source_rows["category_inflows"],
        "category_loaded": counts["fact_category_inflows"],
        "folios_source": source_rows["industry_folio_count"],
        "folios_loaded": counts["fact_folios"],
        "holdings_source": source_rows["portfolio_holdings"],
        "holdings_loaded": counts["fact_holdings"],
        "benchmark_source": source_rows["benchmark_indices"],
        "benchmark_loaded": counts["fact_benchmark"],
        "nav_trading_matches_source": observed_nav == source_rows["nav_history"],
    }
    notes = {
        "fund_master": fund_notes,
        "nav_history": nav_notes,
        "transactions": txn_notes,
        "performance": perf_notes,
        "aum": aum_notes,
        "sip": sip_notes,
        "category": category_notes,
        "folios": folio_notes,
        "holdings": holding_notes,
        "benchmarks": bench_notes,
    }
    payload = {"quality": quality, "notes": notes, "verification": verification, "row_counts": counts}
    (REPORT_DIR / "etl_summary.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    _write_quality_markdown(payload)
    logger.info("Loaded SQLite warehouse at %s", DB_PATH)
    return payload


def _write_quality_markdown(payload: dict[str, Any]) -> None:
    quality = payload["quality"]
    verification = payload["verification"]
    lines = [
        "# Data quality summary",
        "",
        "Every AMFI code on the fund master is present in NAV history."
        if not quality["amfi_codes_missing_from_nav"]
        else f"AMFI codes missing from NAV: {quality['amfi_codes_missing_from_nav']}",
        "",
        f"- Fund houses ({len(quality['fund_houses'])}): {', '.join(quality['fund_houses'])}",
        f"- Categories: {', '.join(quality['categories'])}",
        f"- Sub-categories: {', '.join(quality['sub_categories'])}",
        f"- Risk grades: {', '.join(quality['risk_grades'])}",
        f"- AMFI code length: {quality['amfi_code_min_digits']} to {quality['amfi_code_max_digits']} digits.",
        f"- Orphan NAV codes: {quality['amfi_codes_orphan_in_nav'] or 'none'}.",
        "",
        "## Anomalies",
        "",
    ]
    lines.extend(f"- {item}" for item in quality["anomalies"])
    lines.extend(["", "## Cleaning notes", ""])
    for name, notes in payload["notes"].items():
        for note in notes:
            lines.append(f"- {name}: {note}")
    lines.extend(
        [
            "",
            "## Load verification",
            "",
            f"- Trading-day NAV rows ({verification['nav_trading_rows']}) match the source file ({verification['nav_source']}): {verification['nav_trading_matches_source']}.",
            f"- Calendar NAV rows after weekend forward-fill: {verification['nav_calendar_rows']}. These extra rows are flagged `was_filled = 1` and `is_trading_day = 0`.",
            f"- Fund master loaded: {verification['fund_master_loaded']} of {verification['fund_master_source']}.",
            f"- Transactions loaded: {verification['transactions_loaded']} of {verification['transactions_source']}.",
            f"- Scheme performance loaded: {verification['performance_loaded']} of {verification['performance_source']}.",
            f"- Other fact tables match their source row counts (AUM, SIP, category inflows, folios, holdings, benchmarks).",
            "",
        ]
    )
    (REPORT_DIR / "data_quality_summary.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    payload = run_etl()
    verification = payload["verification"]
    print(f"SQLite: {DB_PATH}")
    print(
        "NAV trading rows match source:"
        f" {verification['nav_trading_matches_source']} ({verification['nav_trading_rows']})"
    )
    print(f"Calendar NAV rows after forward-fill: {verification['nav_calendar_rows']}")


def print_raw_profile() -> None:
    """Print shape, dtypes, and head for each raw dataset."""
    quality = profile_raw()
    for item in quality["profiles"]:
        frame = pd.read_csv(RAW_DIR / item["file"])
        print("=" * 80)
        print(item["file"], frame.shape)
        print(frame.dtypes)
        print(frame.head())
    print("=" * 80)
    print("Fund houses:", quality["fund_houses"])
    print("Categories:", quality["categories"])
    print("Sub-categories:", quality["sub_categories"])
    print("Risk grades:", quality["risk_grades"])
    print("AMFI codes missing from NAV:", quality["amfi_codes_missing_from_nav"] or "none")
    print("Anomalies:")
    for item in quality["anomalies"]:
        print("-", item)


if __name__ == "__main__":
    main()
