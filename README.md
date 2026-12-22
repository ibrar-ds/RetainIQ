# RetainIQ

RetainIQ is a local retail dashboard built with Python, Streamlit and SQLite. Track stock, record sales and payments, and review customer purchase history. Use sales data to estimate churn risk and forecast revenue and product demand.

## Quick start

On Windows, open PowerShell in the project folder with Python 3.11 installed.

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
~~~

Open [RetainIQ](http://127.0.0.1:8501) and create your first Admin account. For later runs, use only the last command.

## Try a synthetic sale history

In a separate demo setup, run `.\.venv\Scripts\python.exe -m app.demo`. Import `data/demo_sales.csv` under **Sales entry → Historical CSV**. On **Dashboard**, choose **CSV history**, **10 May 2024** and **Today**. You should see two orders totalling **£23.00**.

## Local configuration

The app starts without a workbook. For historical analysis, set `RETAINIQ_WORKBOOK` in a private `.env` file and follow the [import and model training guide](docs/GUIDE.md#optional-model-reproduction). Keep databases, credentials and trained models out of Git.

[User guide](docs/GUIDE.md) · [Model evaluation](docs/EVALUATION.md) · [Backup and restore](docs/RESTORE.md)
