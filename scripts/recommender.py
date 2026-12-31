"""Recommend three schemes by Sharpe ratio inside a risk-appetite band."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.config import PROCESSED_DIR

RISK_BANDS = {
    "low": ["Low"],
    "moderate": ["Moderate", "Moderately High"],
    "high": ["High", "Very High"],
}


def recommend(risk_appetite: str, scorecard: pd.DataFrame | None = None, top_n: int = 3) -> pd.DataFrame:
    """Return the top schemes by Sharpe ratio for Low, Moderate, or High risk appetite.

    Moderate includes Moderately High. High includes Very High. The match uses
    the scheme risk grade, and the rank uses the Sharpe ratio computed in this project.
    """
    appetite = risk_appetite.strip().lower()
    if appetite not in RISK_BANDS:
        allowed = ", ".join(sorted(name.title() for name in RISK_BANDS))
        raise ValueError(f"risk_appetite must be one of: {allowed}")
    if scorecard is None:
        scorecard = pd.read_csv(PROCESSED_DIR / "fund_scorecard.csv")
    band = RISK_BANDS[appetite]
    matched = scorecard[scorecard["risk_grade"].isin(band)].copy()
    matched = matched.dropna(subset=["sharpe_ratio"])
    matched = matched.sort_values(["sharpe_ratio", "fund_score"], ascending=False).head(top_n)
    columns = [
        "scheme_name",
        "fund_house",
        "plan",
        "sub_category",
        "risk_grade",
        "sharpe_ratio",
        "sortino_ratio",
        "cagr_3yr_pct",
        "expense_ratio_pct",
        "fund_score",
    ]
    table = matched[columns].reset_index(drop=True)
    table.insert(0, "recommendation_rank", table.index + 1)
    return table


def main() -> None:
    for appetite in ("Low", "Moderate", "High"):
        print(f"\n{appetite} risk appetite")
        print(recommend(appetite).to_string(index=False))


if __name__ == "__main__":
    main()
