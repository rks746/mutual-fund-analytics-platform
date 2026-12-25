"""Compute all metrics, export charts, and write reports/analytics_summary.json."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.charts import build_all_charts
from scripts.insights import build_insights
from scripts.metrics import run_metrics


def main() -> dict:
    """Run metrics, charts and insights (requires the ETL outputs)."""
    result = run_metrics()
    build_all_charts(result["scorecard"], result["cohorts"], result["hhi"])
    return build_insights(result)


if __name__ == "__main__":
    main()
