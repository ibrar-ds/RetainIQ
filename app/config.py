"""Resolve local settings independently of the current working directory."""

import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def workbook_path() -> Path:
    """Prefer a process override, then the project .env, then the local data folder."""
    key = "RETAINIQ_WORKBOOK"
    local = dotenv_values(ROOT / ".env", encoding="utf-8-sig")
    value = os.getenv(key) or local.get(key) or "data/raw/online_retail_II.xlsx"
    return (ROOT / Path(value).expanduser()).resolve()
