"""Role-scoped replenishment and movement estimates. All quantities are in item units."""

from datetime import date, timedelta
from math import ceil, sqrt
import re
from statistics import fmean, pstdev

from app.services import auth, forecast
from app.services.admin import preferences

DAY = timedelta(days=1)


def plan(stock, lead, demand, deviation):
    """Use raw values for decisions. Round only the final order up to whole units."""
    cover = stock / demand if stock is not None and demand else None
    lead_units = safety = point = suggested = None
    if demand is not None and lead is not None:
        lead_units = demand * lead
        safety = 1.65 * deviation * sqrt(lead)
        point = lead_units + safety
        if stock is not None:
            suggested = max(0, ceil(point - stock))
    if stock is None:
        risk = "Unknown"
    elif stock == 0:
        risk = "Out of stock"
    elif demand == 0:
        risk = "No demand"
    elif point is None:
        risk = "Unknown"
    elif cover < lead:
        risk = "High"
    elif stock <= point:
        risk = "Watch"
    else:
        risk = "Low"
    return dict(cover=cover, lead_units=lead_units, safety=safety, point=point,
                suggested=suggested, risk=risk)


def dead_stock(stock, idle, threshold):
    if stock is None or idle is None:
        return None
    return stock > 0 and idle >= threshold


def _classify(rows):
    ranked = sorted((r for r in rows if r["net_pence"] > 0),
                    key=lambda r: (-r["net_pence"], r["code"]))
    total = sum(r["net_pence"] for r in ranked)
    prior = 0
    for r in ranked:
        r["abc"] = "A" if prior*100 < total*80 else "B" if prior*100 < total*95 else "C"
        prior += r["net_pence"]


def _history(conn, source, day, admin):
    """Aggregate in SQLite. The Staff query never reads prices or amounts."""
    money = ",sum(t.amount_pence)" if admin else ""
    start = str(day-89*DAY)
    end = str(day+DAY)
    # Scan the large workbook sequentially. For live items use the product index.
    table = ("items t NOT INDEXED" if source == "retail_ii" else
             "products p CROSS JOIN items t ON t.product_id=p.id AND p.source='live'")
    products = {}
    run = conn.exec_driver_sql
    # Seek both ends of items_product instead of grouping the entire sales history.
    for pid, code, name, stock, lead, movement, first, last in run("""
        SELECT p.id,p.code,p.name,p.stock,p.lead_days,
               (SELECT min(m.recorded_at) FROM stock_movements m
                WHERE m.product_id=p.id AND m.recorded_at<?1),
               (SELECT t.sold_at FROM items t WHERE t.product_id=p.id
                AND t.quantity>0 AND t.sold_at<?1 ORDER BY t.sold_at LIMIT 1),
               (SELECT t.sold_at FROM items t WHERE t.product_id=p.id
                AND t.quantity>0 AND t.sold_at<?1 ORDER BY t.sold_at DESC LIMIT 1)
        FROM products p WHERE p.source=?2 AND p.active=1 ORDER BY p.code
    """, (end, source)):
        first = min((d for d in (movement, first) if d), default=None)
        item = dict(code=code, name=name or code, stock=stock, lead=lead,
                    first=date.fromisoformat(first[:10]) if first else None,
                    last=date.fromisoformat(last[:10]) if last else None, days=[0]*90)
        if admin:
            item.update(net_pence=0, abc=None)
        products[pid] = item
    for line in run(f"""
        SELECT t.product_id,date(t.sold_at),sum(max(t.quantity,0)){money}
        FROM {table} WHERE t.source=? AND t.sold_at>=? AND t.sold_at<?
        GROUP BY t.product_id,date(t.sold_at)
    """, (source, start, end)):
        r = products.get(line[0])
        if r is not None:
            r["days"][89-(day-date.fromisoformat(line[1])).days] = line[2]
            if admin:
                r["net_pence"] += line[3]
    return list(products.values())


def _estimate(r, day, estimates, threshold, simulate, workbook):
    days = r.pop("days")
    first = r.pop("first")
    last = r.pop("last")
    age = (day-first).days + 1 if first else 0
    anchor = last or first
    idle = (day-anchor).days if anchor else None
    if workbook:
        r["stock"] = r["lead"] = None
        if simulate and sum(days) and re.fullmatch(r"[0-9]{5}[A-Za-z]*", r["code"]):
            r.update(stock=ceil(sum(days)*14/90), lead=7)
    window = days[-min(age, 30):] if age else []
    demand = deviation = None
    basis = "New" if age else "Unknown history"
    if age >= 7:
        deviation = pstdev(window)
        if r["code"] in estimates:
            demand = estimates[r["code"]]
            basis = "Forecast"
        else:
            demand = fmean(window)
            basis = f"{len(window)}d average"
    r.update(plan(r["stock"], r["lead"], demand, deviation))
    r.update(demand=demand, basis=basis, idle=idle, last=str(last) if last else None,
             dead=None if workbook else dead_stock(r["stock"], idle, threshold),
             units=sum(days[-30:]), previous=sum(days[-60:-30]) if age >= 60 else None,
             fast=False)


def report(engine, token, source: str, threshold: int = 90, simulate: bool = False):
    admin = auth.require(engine, token, "Inventory insights").role == "Admin"
    if source not in forecast.SOURCES or type(threshold) is not int or not 1 <= threshold <= 3650:
        raise ValueError("Select a valid source and a threshold from 1 to 3650 days.")
    workbook = source == "retail_ii"
    if simulate and not workbook:
        raise ValueError("Simulation applies only to Workbook.")
    day = preferences(engine, token)["app_date"] if workbook else date.today()
    saved = forecast.snapshot(engine, token, source)
    estimates = {}
    if not saved.get("stale"):
        estimates = {s["code"]: fmean(s["estimates"]) for s in saved["series"]
                     if s["target"] == "Products" and len(s["estimates"]) == 30}
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN")
        rows = _history(conn, source, day, admin)
    for row in rows:
        _estimate(row, day, estimates, threshold, simulate, workbook)
    for row in sorted(rows, key=lambda r: (-r["units"], r["code"]))[:10]:
        row["fast"] = row["units"] > 0
    if admin:
        _classify(rows)
    return dict(admin=admin, day=day, rows=rows, stale=saved.get("stale", False))
