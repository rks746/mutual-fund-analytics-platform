"""Fetch live NAV history from mfapi.in and store raw CSV extracts.

This does not replace the provided fund master or NAV history. Live responses
are saved beside the source files so the curated 40-scheme warehouse stays intact.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.config import KEY_SCHEMES, RAW_DIR, ensure_dirs

BASE_URL = "https://api.mfapi.in/mf"
HDFC_TOP_100_DIRECT = 125497


def fetch_scheme(code: int, timeout: int = 20, retries: int = 3) -> dict:
    """GET one scheme payload, retrying on transient HTTP failures."""
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.get(f"{BASE_URL}/{code}", timeout=timeout)
            if response.status_code in {429, 500, 502, 503, 504}:
                raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
            response.raise_for_status()
            payload = response.json()
            if "data" not in payload:
                raise ValueError(f"Scheme {code} response did not contain a data array")
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(1.0 * (2**attempt))
    raise RuntimeError(f"Failed to fetch scheme {code}: {last_error}") from last_error


def payload_to_frame(code: int, payload: dict) -> pd.DataFrame:
    """Flatten mfapi JSON into a raw NAV table."""
    meta = payload.get("meta") or {}
    rows = payload.get("data") or []
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame["nav"] = pd.to_numeric(frame["nav"], errors="coerce")
    frame["date"] = pd.to_datetime(frame["date"], format="%d-%m-%Y", errors="coerce")
    frame["scheme_code"] = int(meta.get("scheme_code", code))
    frame["scheme_name"] = meta.get("scheme_name") or KEY_SCHEMES.get(code, "")
    frame["fund_house"] = meta.get("fund_house")
    frame["scheme_category"] = meta.get("scheme_category")
    return frame


def save_scheme_csv(frame: pd.DataFrame, path: Path) -> None:
    export = frame.copy()
    export["date"] = pd.to_datetime(export["date"]).dt.strftime("%Y-%m-%d")
    columns = ["date", "nav", "scheme_code", "scheme_name", "fund_house", "scheme_category"]
    export[columns].sort_values("date").to_csv(path, index=False)


def warn_if_name_differs(code: int, live_name: str) -> None:
    """Warn when mfapi.in's scheme for a code is not the one named in the brief."""
    expected = KEY_SCHEMES[code].split()[0].lower()
    if expected not in live_name.lower():
        print(f"WARNING: code {code} is '{live_name}' on mfapi.in, not '{KEY_SCHEMES[code]}'")


def fetch_key_schemes() -> pd.DataFrame:
    """Download HDFC Top 100 Direct plus the five comparison schemes."""
    ensure_dirs()
    frames: list[pd.DataFrame] = []
    for code in KEY_SCHEMES:
        payload = fetch_scheme(code)
        frame = payload_to_frame(code, payload)
        if frame.empty:
            raise RuntimeError(f"mfapi.in returned no NAV rows for {code}")
        warn_if_name_differs(code, frame["scheme_name"].iloc[0])
        if code == HDFC_TOP_100_DIRECT:
            save_scheme_csv(frame, RAW_DIR / "live_nav_125497.csv")
        frames.append(frame)
        time.sleep(0.3)
    combined = pd.concat(frames, ignore_index=True)
    save_scheme_csv(combined, RAW_DIR / "live_nav_key_schemes.csv")
    return combined


def main() -> None:
    combined = fetch_key_schemes()
    print(f"Saved live NAV rows: {len(combined)}")
    print(f"Schemes: {sorted(combined['scheme_code'].unique().tolist())}")
    print(f"HDFC Top 100 Direct file: {RAW_DIR / 'live_nav_125497.csv'}")
    print(f"Combined file: {RAW_DIR / 'live_nav_key_schemes.csv'}")


if __name__ == "__main__":
    main()
