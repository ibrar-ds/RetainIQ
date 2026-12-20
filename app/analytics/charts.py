"""Offline, self-contained plots for notebook and browser, without customer IDs."""

from html import escape
from pathlib import Path

import duckdb

from app.analytics.workbook import CACHE


class Bars:
    """A signed horizontal chart with a shared zero baseline and exact labels."""

    def __init__(self, title: str, rows: list):
        self.title = title
        self.rows = rows

    def _repr_html_(self) -> str:
        values = [value for _, value in self.rows]
        low, high = min([0, *values]), max([0, *values])
        scale = 470 / (high - low or 1)
        zero = 100 - low * scale
        height = 55 + 25 * len(values)
        elements = [
            f'<svg viewBox="0 0 750 {height}" xmlns="http://www.w3.org/2000/svg" '
            'style="width:100%;max-width:860px;background:white;font:13px sans-serif">',
            f'<text x="10" y="23" font-weight="bold">{escape(self.title)}</text>',
            f'<path d="M{zero} 34 V{height-10}" stroke="#66758a"/>',
        ]
        for i, (name, value) in enumerate(self.rows):
            y = 50 + i * 25
            x = zero + min(value, 0) * scale
            color = "#2266ab" if value >= 0 else "#b54337"
            elements.extend([
                f'<text x="10" y="{y}">{escape(name)}</text>',
                f'<rect x="{x}" y="{y-12}" width="{abs(value)*scale}" height="14" fill="{color}"/>',
                f'<text x="600" y="{y}">£{value/100:,.2f}</text>',
            ])
        return "".join(elements) + "</svg>"


def plots(folder: Path) -> tuple[Bars, Bars]:
    """Read only included lines and aggregate signed pence before display."""
    with duckdb.connect() as db:
        db.read_parquet([str(folder / f"lines{i}.parquet") for i in (1, 2)]).create_view("lines")
        monthly = db.sql("""
            SELECT strftime(invoice_date, '%Y-%m'), sum(amount_pence)
            FROM lines WHERE included GROUP BY 1 ORDER BY 1""").fetchall()
        cohorts = db.sql("""
            SELECT CASE WHEN identified THEN 'Identified' ELSE 'Anonymous' END, sum(amount_pence)
            FROM lines WHERE included GROUP BY 1 ORDER BY 1""").fetchall()
    return Bars("Monthly net sales · December 2011 is partial", monthly), Bars(
        "Net sales by customer identification", cohorts)


if __name__ == "__main__":
    html = '<!doctype html><meta charset="utf-8"><title>RetainIQ · Sales audit</title>'
    html += "".join(f"<div>{chart._repr_html_()}</div>" for chart in plots(CACHE))
    (CACHE / "sales.html").write_text(html, encoding="utf-8")
