"""Profile the ten provided CSV datasets and record data-quality notes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.etl_pipeline import print_raw_profile


def main() -> None:
    print_raw_profile()


if __name__ == "__main__":
    main()
