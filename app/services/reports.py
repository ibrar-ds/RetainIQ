"""Admin-only, in-memory report generation. No cached queries or shared files."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
from itertools import islice
import unicodedata

from app.services import auth, churn, customers, forecast
from app.services.analytics import SOURCES

BILLS = ("Issued", "Bill", "Customer code", "Customer", "Total GBP", "Paid GBP",
         "Balance GBP", "Status")
HEADERS = {
    "Sales": ("Day", "Bills", "Net units", "Net sales GBP"),
    "Customer ledger": BILLS,
    "Unpaid bills": BILLS,
    "Inventory": ("Product code", "Product", "Category", "Unit", "Stock", "Reorder level",
                  "Lead days", "Selling GBP", "Cost GBP", "Active"),
    "Churn": ("Cutoff", "Version", "Stale", "Horizon days", "Customer code", "Customer", "Probability",
              "Risk band", "12-month spend GBP", "Exposure GBP"),
    "Forecast": ("Target date", "Cutoff", "Version", "Stale", "Target", "Product code",
                 "Product", "Method", "Estimated units", "Estimated sales GBP"),
}
FORMATS = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           "csv": "text/csv"}


@dataclass(frozen=True)
class Filters:
    report: str
    source: str
    start: date | None = None
    end: date | None = None
    code: str = ""


def _validate(f):
    if f.report not in HEADERS or f.source not in SOURCES:
        raise ValueError("Choose a report and source.")
    if f.source == "csv" and f.report not in ("Sales", "Customer ledger", "Unpaid bills"):
        raise ValueError("CSV history supports sales and bill reports only.")
    if f.report == "Inventory" and (f.start or f.end):
        raise ValueError("Inventory is a current snapshot.")
    if any(d is not None and type(d) is not date for d in (f.start, f.end)):
        raise ValueError("Use calendar dates.")
    if f.start and f.end and f.start > f.end:
        raise ValueError("The start date must be on or before the end date.")
    if f.code and f.report == "Sales":
        raise ValueError("Daily totals do not accept customer filters.")


def _gbp(pence):
    return None if pence is None else Decimal(pence).scaleb(-2)


def _sales(run, source, bounds):
    # Anonymous daily aggregates retain blocked sales without customer details.
    if source == "csv":
        return run("""
            SELECT i.issued_on,count(DISTINCT i.number),sum(t.quantity),
                   sum(t.quantity*t.unit_pence)
            FROM csv_invoices i JOIN csv_items t ON t.invoice=i.number
            WHERE i.issued_on BETWEEN ? AND ? GROUP BY i.issued_on ORDER BY 1
        """, bounds)
    # Aggregate in invoice order before grouping by day to avoid sorting every line.
    return run("""
        SELECT date(issued_at),count(*),sum(units),sum(net)
        FROM (
            SELECT i.issued_at,sum(t.quantity) AS units,sum(t.amount_pence) AS net
            FROM invoices i INDEXED BY invoices_date CROSS JOIN items t ON t.invoice_id=i.id
            WHERE i.source=? AND date(i.issued_at) BETWEEN ? AND ?
            GROUP BY i.issued_at,i.id
        ) GROUP BY 1 ORDER BY 1
    """, (source, *bounds))


def _records(engine, token, f):
    low, high = str(f.start or date.min), str(f.end or date.max)
    if f.report == "Churn":
        data = churn.snapshot(engine, token, f.source)
        state = data["state"]
        for row in data["rows"]:
            if low <= state["cutoff"] <= high and (not f.code or f.code == row["code"]):
                yield (state["cutoff"], state["version"], data["stale"], state.get("horizon", 90), row["code"],
                       row["name"], row["probability"], row["band"], _gbp(row["spend"]),
                       _gbp(row["exposure"]))
        return
    if f.report == "Forecast":
        data = forecast.snapshot(engine, token, f.source)
        for item in data["series"]:
            if f.code and item["code"] != f.code:
                continue
            money = item["target"] == "Revenue"
            for day, value in zip(data["dates"], item["estimates"]):
                if low <= day <= high:
                    yield (day, data["cutoff"], data["version"], data["stale"], item["target"],
                           item["code"], item.get("name"), item["method"],
                           None if money else value, value if money else None)
        return
    with engine.connect() as conn:
        run = conn.exec_driver_sql
        if f.report == "Sales":
            for day, bills, units, total in _sales(run, f.source, (low, high)):
                yield day, bills, units, _gbp(total)
        elif f.report == "Inventory":
            for r in run("""
                SELECT p.code,p.name,c.name,p.unit,p.stock,p.reorder_level,p.lead_days,
                       p.selling_pence,p.cost_pence,p.active
                FROM products p LEFT JOIN categories c ON p.category_id=c.id
                WHERE p.source=? AND (?='' OR p.code=?) ORDER BY p.code
            """, (f.source, f.code, f.code)):
                yield (*r[:7], _gbp(r[7]), _gbp(r[8]), bool(r[9]))
        else:
            for row in run("""
                SELECT * FROM visible_bills WHERE source=? AND date(issued_at) BETWEEN ? AND ?
                  AND (?='' OR code=?) AND (?=1 OR code IS NOT NULL)
                  AND (?=0 OR paid<total)
                ORDER BY issued_at,number
            """, (f.source, low, high, f.code, f.code, int(f.report == "Unpaid bills"),
                  int(f.report == "Unpaid bills"))).mappings():
                b = customers._bill(row)
                yield (b["issued_at"], b["number"], b["code"], b["name"], _gbp(b["total"]),
                       _gbp(b["paid"]), _gbp(b["due"]), b["status"])


def _safe(value):
    """Quote dangerous text while keeping genuine numbers numeric."""
    if not isinstance(value, str):
        return value
    text = "".join(c if c in "\r\n\t" or unicodedata.category(c) != "Cc" else " "
                   for c in value)
    first = next((c for c in text if not c.isspace() and unicodedata.category(c) != "Cf"), "")
    if first in ("=", "+", "-", "@", "＝", "＋", "－", "＠") or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def _indicators(kind, row):
    """Return one vote per matching row, skipping unknown denominators."""
    if kind == "Sales":
        return {"Positive sales days": row[3] > 0, "Positive net unit days": row[2] > 0,
                "Days with multiple bills": row[1] > 1}
    if kind == "Churn":
        return {band + " risk": row[7] == band for band in ("High", "Medium", "Low")}
    if kind == "Inventory":
        stock, level = row[4:6]
        return {"In stock": None if stock is None else stock > 0,
                "At or below reorder level": None if None in (stock, level) else stock <= level,
                "Cost recorded": row[8] is not None}
    if kind == "Forecast":
        label = {"Revenue": "Positive sales days", "Units": "Positive unit days",
                 "Products": "Positive product forecasts"}[row[4]]
        estimate = row[9] if row[4] == "Revenue" else row[8]
        return {label: None if estimate is None else estimate > 0}
    return {status: row[7] == status for status in ("Paid", "Partial", "Unpaid")
            if row[7] != "Unknown"}


@dataclass
class Summary:
    rows: list
    indicators: list
    count: int
    totals: dict


def _measures(kind: str, row: tuple) -> dict:
    if kind == "Sales":
        return {"Bills": row[1], "Net units": row[2], "Net sales": row[3]}
    if kind == "Inventory":
        return {"Active products": int(row[9]),
                "Out of stock": None if row[4] is None else int(row[4] == 0)}
    if kind == "Churn":
        return {"High risk": int(row[7] == "High"), "Estimated exposure": row[9]}
    if kind == "Forecast":
        # Product forecasts are independent of the shop-wide units estimate.
        label = {"Revenue": "Estimated sales", "Units": "Estimated units",
                 "Products": "Product units"}[row[4]]
        return {label: row[9] if row[4] == "Revenue" else row[8]}
    return {"Net purchases": row[4], "Paid": row[5], "Balance": row[6]}


def summary(engine, token, filters: Filters) -> Summary:
    """Aggregate the full filtered report while retaining only the preview."""
    auth.require(engine, token, "Reports")
    _validate(filters)
    rows, counts, totals = [], {}, {}
    count = 0
    for row in _records(engine, token, filters):
        count += 1
        if len(rows) < 21:
            rows.append(row)
        for label, value in _measures(filters.report, row).items():
            if label == "Product units" and not filters.code:
                continue
            if value is not None:
                totals[label] = totals.get(label, 0) + value
        for label, matches in _indicators(filters.report, row).items():
            if matches is not None:
                n, total = counts.get(label, (0, 0))
                counts[label] = (n + int(matches), total + 1)
    indicators = [(label, n, total, f"{n:,} of {total:,} records")
                  for label, (n, total) in counts.items()]
    return Summary(rows, indicators, count, totals)


def overview(engine, token, filters):
    result = summary(engine, token, filters)
    return result.rows, result.indicators


def preview(engine, token, filters):
    auth.require(engine, token, "Reports")
    _validate(filters)
    return list(islice(_records(engine, token, filters), 21))


def download(engine, token, filters, fmt):
    """Reauthorize at click time and re-query using immutable filters."""
    auth.require(engine, token, "Reports")
    _validate(filters)
    if fmt not in FORMATS:
        raise ValueError("Unsupported download format.")
    headers = HEADERS[filters.report]
    rows = (tuple(_safe(v) for v in r) for r in _records(engine, token, filters))
    if fmt == "csv":
        buffer = StringIO(newline="")
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerow(headers)
        writer.writerows(rows)
        content = buffer.getvalue().encode("utf-8-sig")
    else:
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.title = filters.report
        sheet.freeze_panes = "A2"
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        sheet.auto_filter.ref = sheet.dimensions
        for column in sheet.columns:
            header = column[0].value
            sheet.column_dimensions[column[0].column_letter].width = max(18, len(header)+4)
            if header.endswith("GBP") or header == "Probability":
                for cell in column[1:]:
                    cell.number_format = "0.00%" if header == "Probability" else "#,##0.00"
        stream = BytesIO()
        book.save(stream)
        book.close()
        content = stream.getvalue()
    auth.require(engine, token, "Reports")
    return content
