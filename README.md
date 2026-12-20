# RetainIQ

Local retail dashboard for Windows and Python 3.11. The current preview supports navigation through eleven pages. It checks whether a workbook exists without opening it. The dashboard uses dashes for missing measurements. Authentication, database import, transactions and predictions are pending. Keep this preview on localhost.

## Quick start

Run PowerShell from the RetainIQ repository root. Skip environment creation when .venv already exists.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Open http://127.0.0.1:8501 or the local port shown in the terminal. Stop with Ctrl+C. After installation the preview works offline. Use the project root so Streamlit loads .streamlit/config.toml.

## Local configuration

No workbook is required. To use a local path, copy .env.example to .env if absent and set RETAINIQ_WORKBOOK. Use forward slashes. Relative paths resolve from the repository root. The process environment overrides .env. Keep the workbook and .env private. File presence does not indicate validated data.

## Development

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Streamlit AppTest checks the dashboard and page transitions offline. Training dependencies will be added separately to requirements-ml.txt when needed. See the [roadmap](docs/ROADMAP.md) and [acceptance plan](docs/TRACEABILITY.md).

## Offline workbook analysis

Install requirements-dev.txt as above or just requirements-data.txt for the three standalone commands below. Run from the repository root. The example assumes the original private workbook is in the sibling reference folder.

```powershell
$env:RETAINIQ_WORKBOOK = (Resolve-Path '..\Final Year Project\Data Set\online_retail_II.xlsx').Path
.\.venv\Scripts\python.exe -m app.analytics.workbook
.\.venv\Scripts\python.exe -m app.analytics.audit
.\.venv\Scripts\python.exe -m app.analytics.charts
```

Run each command only after the previous command succeeds. Extraction refreshes both cached sheets. Audit refreshes classified partitions, quality.json and the isolated demo_inventory.parquet. Open data/processed/retail/sales.html locally or use notebooks/01_eda_cleaning.ipynb in a Python notebook environment with the data dependencies installed. No database or live stock is changed. Keep data outputs private and clear notebook outputs before staging. See the [field definitions and simulation rules](docs/DATA_DICTIONARY.md).
