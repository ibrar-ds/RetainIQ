"""Country summaries for the historical workbook. No customer details leave this module."""

from collections import defaultdict
import json
from statistics import fmean

from app.services import analytics, auth, churn

ALIASES = {"USA": "United States of America", "EIRE": "Ireland",
           "RSA": "South Africa", "Czech Republic": "Czechia", "UK": "United Kingdom"}


def summary(engine, token, interval, category=None, risk=False):
    actor = auth.require(engine, token, "Dashboard")
    if actor.role != "Admin":
        raise PermissionError("Access denied.")
    scores, snapshot = {}, None
    if risk:
        snapshot = churn.snapshot(engine, token, "retail_ii")
        scores = {r["code"]: r["probability"] for r in snapshot["rows"]}
        if not scores:
            return [], snapshot["state"], snapshot["stale"]
    start, end = interval
    args = (start.isoformat(), (end + analytics.DAY).isoformat())
    buckets = defaultdict(lambda: dict(revenue=0, orders=0, buyers=set()))
    with engine.connect() as conn:
        run = conn.exec_driver_sql
        clause = ""
        if category is not None:
            ids = analytics._groups(run, "retail_ii").get(category, [])
            clause = " AND t.product_id IN (SELECT value FROM json_each(?))"
            args += (json.dumps(ids),)
        records = run(f"""
            SELECT i.country, c.code, sum(t.amount_pence), max(t.quantity>0)
            FROM invoices i INDEXED BY invoices_date JOIN items t ON i.id=t.invoice_id
            LEFT JOIN customers c ON c.id=i.customer_id
            WHERE i.source='retail_ii' AND i.issued_at>=? AND i.issued_at<? {clause}
            GROUP BY i.issued_at,i.id""", args)
        for name, code, amount, purchase in records:
            name = (name or "").strip() or "Unspecified"
            group = buckets[ALIASES.get(name, name)]
            group["revenue"] += amount
            group["orders"] += purchase
            if purchase and code:
                group["buyers"].add(code)
    rows = []
    for name, group in buckets.items():
        buyers = group.pop("buyers")
        values = [scores[k] for k in buyers if k in scores]
        rows.append(dict(country=name, **group, customers=len(buyers), scored=len(values),
                         risk=fmean(values)*100 if values else None))
    return rows, snapshot["state"] if risk else {}, snapshot["stale"] if risk else False
