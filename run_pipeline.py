"""Master script: ETL -> metrics and charts -> report, slides and dashboard previews.

    python run_pipeline.py          # offline, uses the provided CSVs
    python run_pipeline.py --live   # also refresh the live NAV extracts from mfapi.in
"""

from __future__ import annotations

import argparse
import logging

from scripts import build_reports, compute_metrics, etl_pipeline, live_nav_fetch


def main() -> None:
    """Execute every pipeline stage in order."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="fetch live NAV first")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("pipeline")
    if args.live:
        try:
            live_nav_fetch.main()
        except RuntimeError as exc:
            log.warning("Live fetch failed, continuing offline: %s", exc)
    etl_pipeline.run_etl()
    log.info("ETL complete")
    compute_metrics.main()
    log.info("Metrics and charts complete")
    build_reports.main()
    log.info("Report, slides and previews complete")


if __name__ == "__main__":
    main()
