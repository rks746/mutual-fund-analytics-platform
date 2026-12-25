# Mutual Fund Analytics Platform

ETL, SQLite warehouse, performance and risk analytics, report and slides for 40 Indian mutual fund schemes.

## Setup (Python 3.10+)

    python -m venv .venv
    .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt

## Run

    python run_pipeline.py           # add --live to refresh mfapi.in extracts
    python -m scripts.data_ingestion # print shape, dtypes and head of each raw CSV
    python -m scripts.live_nav_fetch
    python -m scripts.recommender
    jupyter notebook notebooks/

## Datasets (data/raw)

01 fund master, 02 NAV history, 03 fund-house AUM, 04 monthly SIP inflows, 05 category inflows,
06 folio counts, 07 scheme performance, 08 investor transactions, 09 portfolio holdings,
10 benchmark indices. Column definitions: `reports/data_dictionary.md`.

## Outputs

- `data/processed/` cleaned and computed CSVs; `data/db/bluestock_mf.db` (git-ignored)
- `sql/schema.sql`, `sql/queries.sql`
- `reports/Final_Report.pdf`, `reports/Bluestock_MF_Presentation.pptx`, `reports/charts/`
- Notebooks map to the brief's names: 03 = EDA_Analysis, 04 = Performance_Analytics, 05 = Advanced_Analytics.

## Dashboard

The `.pbix` must be built in Power BI Desktop: follow `dashboard/BUILD_GUIDE.md`.
`dashboard/previews/` holds Python-rendered layout previews.

## Known limitations

- NAV series are nearly uncorrelated with each other and with the indices, so they appear simulated.
  Alpha, beta, tracking error and correlation are not market evidence.
- Under 5 years of NAV, so 5-year CAGR is blank.
- Several AMFI codes in the brief resolve to other schemes on mfapi.in; the live fetch warns about this.
