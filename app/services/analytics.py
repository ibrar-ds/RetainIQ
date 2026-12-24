"""Role-scoped sales snapshots. Cache only deterministic category labels here."""

from calendar import monthrange
from functools import lru_cache
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json

from app.services import auth

PERIODS = ("Today", "Week", "Month", "Year")
SOURCES = {"retail_ii": "Workbook", "live": "Live shop", "csv": "CSV history"}
DEMO_DATE = date(2011, 12, 9)
DAY = timedelta(days=1)
RULES = {
    "Bags": ("BAG", "PURSE", "WALLET"),
    "Kitchen": ("MUG", "CUP", "PLATE", "BOWL", "CAKE", "TEAPOT", "SPOON", "KITCHEN"),
    "Seasonal": ("CHRISTMAS", "XMAS", "EASTER"),
    "Stationery": ("NOTEBOOK", "PENCIL", "PEN", "CARD", "PAPER"),
    "Home decor": ("CANDLE", "HEART", "HOLDER", "CLOCK", "FRAME", "LANTERN", "LIGHT"),
    "Toys": ("TOY", "GAME", "PUZZLE", "DOLL"),
}


@lru_cache(maxsize=8192)
def inferred_category(name):
    words = set((name or "").upper().replace("-", " ").split())
    return next((label for label, keys in RULES.items() if words.intersection(keys)), "Unclassified")


def windows(day: date, period: str):
    """Return inclusive dates. Compare equivalent elapsed calendar periods."""
    if period == "Today":
        return (day, day), (day-DAY, day-DAY)
    if period == "Week":
        start = day - DAY * day.weekday()
        return (start, day), (start-7*DAY, day-7*DAY)
    if period == "Month":
        start = day.replace(day=1)
        last = start-DAY
        end = last if (day+DAY).day == 1 else last.replace(day=min(last.day, day.day))
        return (start, day), (last.replace(day=1), end)
    if period == "Year":
        start = day.replace(month=1, day=1)
        end = day.replace(year=day.year-1, day=min(day.day, monthrange(day.year-1, day.month)[1]))
        return (start, day), (start.replace(year=day.year-1), end)
    raise ValueError("Invalid period.")


def percent(current, previous):
    if current is None or not previous:
        return None
    return 100 * (current-previous) / abs(previous)


def _groups(run, source):
    if source == "csv":
        return {}
    groups = {}
    for pid, name, category in run("""
        SELECT p.id,p.name,c.name FROM products p
        LEFT JOIN categories c ON c.id=p.category_id WHERE p.source=?
    """, (source,)):
        label = category or (inferred_category(name) if source == "retail_ii" else "Unclassified")
        groups.setdefault(label, []).append(pid)
    return groups


def categories(engine, token, source):
    auth.require(engine, token, "Dashboard")
    with engine.connect() as conn:
        return sorted(_groups(conn.exec_driver_sql, source))


def _average(total, orders):
    if orders:
        return int((Decimal(total) / orders).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return None


def _series(period, start, end):
    if period == "Today":
        return [f"{h:02}:00" for h in range(24)]
    if period == "Year":
        return [date(2000, m, 1).strftime("%b") for m in range(1, end.month+1)]
    return [(start+i*DAY).strftime("%a" if period == "Week" else "%d")
            for i in range((end-start).days+1)]


def _snapshot(run, source, period, interval, admin, ids):
    start, end = interval
    bounds = (start.isoformat(), (end+DAY).isoformat())
    labels = _series(period, start, end)
    if period == "Today" and source == "csv":
        labels = ["Day"]
    series = [{"units": 0} for _ in labels]
    result = dict(labels=labels, series=series, units=0, has_data=False, interval=interval)
    if admin:
        for point in series:
            point.update(revenue=0, orders=0, new=0)
    # Project only quantities for Staff, including in intermediate result rows.
    if source == "csv":
        extra = "" if not admin else """
            ,sum(t.quantity*t.unit_pence),1,
            i.number=(SELECT x.number FROM csv_invoices x WHERE x.customer_code=i.customer_code
                      ORDER BY x.issued_on,x.number LIMIT 1)"""
        rows = run(f"""SELECT i.issued_on,sum(t.quantity){extra}
                       FROM csv_invoices i JOIN csv_items t ON t.invoice=i.number
                       WHERE i.issued_on>=? AND i.issued_on<? GROUP BY i.number""", bounds)
    else:
        extra = "" if not admin else """
            ,sum(t.amount_pence),max(t.quantity>0),
            i.id=(SELECT x.id FROM invoices x WHERE x.customer_id=i.customer_id
                  AND EXISTS (SELECT 1 FROM items y WHERE y.invoice_id=x.id AND y.quantity>0)
                  ORDER BY x.issued_at,x.id LIMIT 1)"""
        category = " AND t.product_id IN (SELECT value FROM json_each(?))" if ids is not None else ""
        args = (source, *bounds) + ((json.dumps(ids),) if ids is not None else ())
        rows = run(f"""SELECT i.issued_at,sum(t.quantity){extra}
                       FROM invoices i INDEXED BY invoices_date JOIN items t ON t.invoice_id=i.id
                       WHERE i.source=? AND i.issued_at>=? AND i.issued_at<? {category}
                       GROUP BY i.issued_at,i.id""", args)
    for row in rows:
        timestamp, units = row[:2]
        if period == "Today":
            index = int(timestamp[11:13] or 0)
        elif period == "Year":
            index = int(timestamp[5:7])-1
        else:
            index = (date.fromisoformat(timestamp[:10])-start).days
        point = series[index]
        result["has_data"] = True
        point["units"] += units
        result["units"] += units
        if admin:
            amount, purchase, first = row[2:]
            point["revenue"] += amount
            point["orders"] += purchase
            point["new"] += int(bool(first and purchase))
    if admin:
        for point in series:
            point["average"] = _average(point["revenue"], point["orders"])
        for key in ("revenue", "orders", "new"):
            result[key] = sum(p[key] for p in series)
        result["average"] = _average(result["revenue"], result["orders"])
        result["receipts"] = result["open"] = None
        if source == "live" and ids is None:
            result["receipts"] = run("""
                SELECT coalesce(sum(amount_pence),0) FROM payments
                WHERE paid_at>=? AND paid_at<?""", bounds).scalar_one()
            result["open"] = run("""
                SELECT coalesce(sum((SELECT sum(amount_pence) FROM items WHERE invoice_id=i.id)
                     - (SELECT coalesce(sum(amount_pence),0) FROM payments
                        WHERE invoice_id=i.id AND paid_at<?)),0)
                FROM invoices i WHERE source='live' AND issued_at<?""",
                (bounds[1], bounds[1])).scalar_one()
    return result


def _leaders(run, source, interval, ids):
    """Rank product codes by net units without retrieving money or customer fields."""
    start, end = interval
    bounds = (start.isoformat(), (end+DAY).isoformat())
    if source == "csv":
        rows = run("""
            SELECT t.product AS code,sum(t.quantity) AS units FROM csv_invoices i
            JOIN csv_items t ON t.invoice=i.number WHERE i.issued_on>=? AND i.issued_on<?
            GROUP BY t.product ORDER BY units DESC,code LIMIT 5""", bounds)
    else:
        clause = " AND t.product_id IN (SELECT value FROM json_each(?))" if ids is not None else ""
        args = (source, *bounds) + ((json.dumps(ids),) if ids is not None else ())
        rows = run(f"""
            SELECT p.code,p.name,sum(t.quantity) AS units
            FROM invoices i INDEXED BY invoices_date JOIN items t ON i.id=t.invoice_id
            JOIN products p ON p.id=t.product_id
            WHERE i.source=? AND i.issued_at>=? AND i.issued_at<? {clause}
            GROUP BY p.id HAVING sum(t.quantity)>0 ORDER BY units DESC,p.code LIMIT 5""", args)
    return [dict(r) for r in rows.mappings()]


def save_targets(engine, token, source, day, period, *, revenue, orders, units):
    """Store full-period goals. Revenue is in pence and zero disables a goal."""
    goals = dict(revenue=revenue, orders=orders, units=units)
    if source not in SOURCES or any(type(v) is not int or not 0 <= v <= 10**12
                                    for v in goals.values()):
        raise ValueError("Invalid sales targets.")
    start = windows(day, period)[0][0]
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("BEGIN IMMEDIATE")
        actor = auth._account(conn, token)
        if not actor or actor.role != "Admin":
            raise PermissionError("Access denied.")
        run("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
            (f"targets:{source}:{period}:{start}", json.dumps(goals)))
        auth._event(conn, "sales_targets_saved", actor.id)
    return goals


def _latest_activity(run, source, ids, through):
    """Use the same invoice date and product filters as the dashboard."""
    bounds = ("1900-01-01", str(through + DAY))
    if source == "csv":
        stamp = run("""
            SELECT max(i.issued_on) FROM csv_invoices i
            WHERE i.issued_on>=? AND i.issued_on<?
            AND EXISTS (SELECT 1 FROM csv_items t WHERE t.invoice=i.number)
        """, bounds).scalar()
    else:
        product = "AND t.product_id IN (SELECT value FROM json_each(?))" if ids else ""
        args = (source, *bounds) + ((json.dumps(ids),) if ids else ())
        stamp = run(f"""
            SELECT i.issued_at FROM invoices i INDEXED BY invoices_date
            WHERE i.source=? AND i.issued_at>=? AND i.issued_at<?
            AND EXISTS (SELECT 1 FROM items t WHERE t.invoice_id=i.id {product})
            ORDER BY i.issued_at DESC LIMIT 1
        """, args).scalar()
    return date.fromisoformat(stamp[:10]) if stamp else None


def report(engine, token, source, day, period, category=None, *, page="Dashboard", compare=True,
           latest_through=None):
    """Read current and prior figures under one snapshot, without cross-user results."""
    if source not in SOURCES or page not in ("Dashboard", "Revenue"):
        raise ValueError("Invalid report.")
    current, previous = windows(day, period)
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("BEGIN")
        actor = auth._account(conn, token)
        if not actor or page not in actor.pages:
            raise PermissionError("Access denied.")
        admin = actor.role == "Admin"
        ids = None
        if category is not None:
            ids = _groups(run, source).get(category)
            if not ids:
                raise ValueError("Choose an available category.")
        now = _snapshot(run, source, period, current, admin, ids)
        prior = _snapshot(run, source, period, previous, admin, ids) if compare else None
        stock = None
        if source == "live":
            stock = dict(run("""
                SELECT count(*) AS active,
                       count(*) FILTER (WHERE stock>0 AND stock<=reorder_level) AS low,
                       count(*) FILTER (WHERE stock=0) AS critical
                FROM products WHERE source='live' AND active=1
                AND (? IS NULL OR category_id=(SELECT id FROM categories WHERE name=?))
            """, (category, category)).mappings().one())
        leaders = _leaders(run, source, current, ids) if page == "Dashboard" else []
        targets = {}
        if admin and page == "Dashboard" and category is None:
            saved = run("SELECT value FROM settings WHERE key=?",
                        (f"targets:{source}:{period}:{current[0]}",)).scalar()
            if saved:
                targets = json.loads(saved)
        result = dict(current=now, previous=prior, stock=stock, admin=admin,
                      leaders=leaders, targets=targets)
        if page == "Dashboard" and not now["has_data"] and latest_through:
            result["latest"] = _latest_activity(run, source, ids, latest_through)
        return result
