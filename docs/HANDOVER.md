# RetainIQ handover

[Private repository](https://github.com/ibrar-ds/RetainIQ) · [Verified application revision](https://github.com/ibrar-ds/RetainIQ/commit/a49219f5454fe6ac549a4935349a45ffc00c6b71) · [Windows CI](https://github.com/ibrar-ds/RetainIQ/actions/runs/51126900066)

## Reproduce on Windows

Use Git with access to the private repository, 64-bit Python 3.11 with the Windows launcher and an internet connection for the clone and package installation. Run PowerShell from a writable parent folder. Stop if any command fails. The following commands use a new folder each time. They leave the original shop untouched.

```powershell
$demo = "RetainIQ-demo-" + (Get-Date -Format yyyyMMdd-HHmmss)
if (Test-Path $demo) { throw "Choose an unused folder" }
git clone --branch main --single-branch https://github.com/ibrar-ds/RetainIQ.git $demo
if ($LASTEXITCODE) { throw "Clone failed" }
Set-Location -LiteralPath $demo
git rev-parse HEAD
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.demo
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

If main has moved, use `git switch --detach a49219f5454fe6ac549a4935349a45ffc00c6b71` immediately after entering the new clone to reproduce the tested revision. Keep the handover guide open separately. Use the local URL printed by Streamlit. If another copy is running, append `--server.port 8511` and use the demo URL. Stop the terminal server with Ctrl+C.

## Five-minute viva

| Time | Action | Point to explain |
| --- | --- | --- |
| 0–1 min | Open the demo URL. Create the first Admin and sign in. Show the toolbar. | Each fresh database has its own accounts. No password ships with the project. |
| 1–2 min | Open Sales entry → Historical CSV. Upload `data/demo_sales.csv`, preview three lines in two bills and confirm. | A repeated invoice payment counts once. Identical reimports add nothing. |
| 2–3 min | Open Dashboard → CSV history. Set App date to 10 May 2024 and select Today. | Two orders, two new customers and £23 net sales. CSV dates have daily resolution. |
| 3–4 min | Open Customers and bills → CSV history → All bills. Search for DEMO-1. | The £15 order has £5 paid and £10 outstanding. Historical uploads leave live inventory unchanged. |
| 4–5 min | Show Churn risk and Forecast. Try refresh without local artifacts. Return to Dashboard and sign out. | The app reports the missing inputs. Empty predictions do not imply zero risk or demand. |

## Optional private setup

Use a separate project folder for real shop data. Back up any existing database before importing history. The [README](../README.md#local-configuration) covers local configuration. Place a compatible two-sheet workbook in `data/raw/online_retail_II.xlsx` or set `RETAINIQ_WORKBOOK` in a private `.env`. An environment variable takes precedence. Follow the [offline commands](GUIDE.md#optional-model-reproduction) for extraction, audit, import and training. Only load trusted model files. Keep credentials, local data, backups, exports and trained files out of Git. Email delivery is optional. A clone does not restore an existing shop. See [restore instructions](RESTORE.md).

## Scope

The verification uses a separate checkout and Python environment on the same Windows machine. It covers setup, automated tests and a synthetic shop. It does not establish accuracy on a new business, availability on other operating systems or successful delivery through an external email account. The historical [evaluation](EVALUATION.md) documents model limits.

## Verification record

| Check at the linked revision | Result |
| --- | --- |
| GitHub main and fresh clone SHA | Pass · identical at verification |
| Isolated Windows installation | Pass · Python 3.11.9, SQLite 3.45.1, pip check clean |
| Fresh local suite | Pass · 87 tests in 116.90 seconds |
| Windows GitHub Actions | Pass · Synthetic tests completed on the verified revision |
| Localhost and synthetic data | Pass · Chrome checked sign-in, all 11 pages at desktop and mobile widths and sign-out. The demo import produced £23.00, two orders, two new customers and four units. Repeating the import added zero invoices. |
| Missing models | Pass · refresh warnings, no invented scores or forecasts |
| Local workbook settings | Pass · temporary path and environment override, no private workbook used |

The local suite reported 12 upstream Prophet warnings about a deprecated pandas argument. The optional browser check used a separate Playwright installation and Chrome.
