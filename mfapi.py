import time
from pathlib import Path
import pandas as pd
import requests

BASE_URL = "https://api.mfapi.in/mf"
RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

SCHEMES = {
    125497: "HDFC Top 100 Direct",
    119551: "SBI Bluechip",
    120503: "ICICI Bluechip",
    118632: "Nippon Large Cap",
    119092: "Axis Bluechip",
    120841: "Kotak Bluechip",
}


def fetch_scheme(code: int, timeout: int = 15, retries: int = 3) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.get(f"{BASE_URL}/{code}", timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.0 * (2**attempt))
    raise RuntimeError(f"Failed to fetch scheme {code}: {last_err}")


def main() -> None:
    master_rows = []
    history_frames = []

    # 1 & 2. Fetch all 6 schemes once and save each scheme's raw CSV separately
    for code in SCHEMES:
        payload = fetch_scheme(code)
        meta = payload.get("meta", {})
        rows = payload.get("data", [])

        if not meta or not rows:
            print(f"[WARN] Empty payload for code {code}")
            continue

        scheme_code = int(meta.get("scheme_code", code))
        scheme_name = meta.get("scheme_name", SCHEMES[code])

        raw_df = pd.DataFrame(rows)
        raw_df["scheme_code"] = scheme_code
        raw_df["scheme_name"] = scheme_name
        raw_cols = [c for c in ["date", "nav", "scheme_code", "scheme_name"] if c in raw_df.columns]
        raw_df[raw_cols].to_csv(RAW_DIR / f"nav_{scheme_code}.csv", index=False)

        master_rows.append({
            "scheme_code": scheme_code,
            "scheme_name": scheme_name,
            "fund_house": meta.get("fund_house"),
            "scheme_type": meta.get("scheme_type"),
            "scheme_category": meta.get("scheme_category"),
            "isin_growth": meta.get("isin_growth"),
            "isin_div_reinvestment": meta.get("isin_div_reinvestment"),
        })

        parsed_df = raw_df.copy()
        parsed_df["nav_parsed"] = pd.to_numeric(parsed_df["nav"], errors="coerce")
        parsed_df["date_parsed"] = pd.to_datetime(parsed_df["date"], format="%d-%m-%Y", errors="coerce")
        history_frames.append(parsed_df)

        time.sleep(0.25)

    if not master_rows or not history_frames:
        raise RuntimeError("No scheme data was fetched; aborting exploration and validation.")

    fund_master = pd.DataFrame(master_rows).drop_duplicates(subset=["scheme_code"])
    fund_master.to_csv(RAW_DIR / "fund_master.csv", index=False)

    nav_history = pd.concat(history_frames, ignore_index=True)

    # 3. Explore fund_master & AMFI scheme code structure
    print("=== Unique Fund Houses ===")
    print(fund_master["fund_house"].dropna().unique().tolist())

    print("\n=== Unique Scheme Types (categories) ===")
    print(fund_master["scheme_type"].dropna().unique().tolist())

    print("\n=== Unique Scheme Categories (sub-categories) ===")
    print(fund_master["scheme_category"].dropna().unique().tolist())

    print("\n=== Risk Grades ===")
    print("Not provided by mfapi.in meta JSON; derive separately or flag as null.")

    print("\n=== AMFI Code Check ===")
    print(
        fund_master[["scheme_code", "scheme_name"]].assign(
            digits=lambda d: d["scheme_code"].astype(str).str.len(),
            is_numeric=lambda d: d["scheme_code"].apply(lambda x: isinstance(x, int)),
        )
    )

    # 4. Validate AMFI codes & write short data quality summary
    master_codes = set(fund_master["scheme_code"])
    history_codes = set(nav_history["scheme_code"].dropna().astype(int))

    missing_in_history = sorted(master_codes - history_codes)
    orphan_in_history = sorted(history_codes - master_codes)
    null_navs = int(nav_history["nav_parsed"].isna().sum())
    bad_dates = int(nav_history["date_parsed"].isna().sum())
    dup_rows = int(nav_history.duplicated(subset=["scheme_code", "date_parsed"]).sum())

    summary_lines = [
        "# NAV Data Quality Summary",
        f"- Schemes in `fund_master`: {len(master_codes)}",
        f"- Schemes present in `nav_history`: {len(history_codes)}",
        f"- Master codes missing from `nav_history`: {missing_in_history or 'None'}",
        f"- Orphan codes in `nav_history`: {orphan_in_history or 'None'}",
        f"- Total NAV rows: {len(nav_history)}",
        f"- Unparseable/null NAV values: {null_navs}",
        f"- Unparseable dates: {bad_dates}",
        f"- Duplicate (scheme_code, date) pairs: {dup_rows}",
        "- Risk grades: Not in `mfapi.in` response; requires external mapping.",
    ]
    summary_path = RAW_DIR / "data_quality_summary.md"
    summary_path.write_text("\n".join(summary_lines), encoding="utf-8")
    print("\n" + "\n".join(summary_lines))


if __name__ == "__main__":
    main()