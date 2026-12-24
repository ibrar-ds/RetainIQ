"""Offline daily forecasting. All predictors are reconstructed at each origin."""

from datetime import date, timedelta
import sqlite3
import numpy as np
import pandas as pd

METHODS = ("Naive", "Weekly naive", "Prophet", "XGBoost")
TARGETS = ("Revenue", "Units", "Products")
DAY = timedelta(days=1)
H = 30


def metrics(actual, predicted):
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    error = np.abs(a - p)
    denom = np.abs(a) + np.abs(p)
    ratio = np.divide(error, denom, out=np.zeros_like(error), where=denom != 0)
    return dict(MAE=float(error.mean()), RMSE=float(np.sqrt(np.mean(error**2))),
                sMAPE=float(200 * ratio.mean()))


def _lags(history, weekday):
    return [history[-i] for i in (1, 7, 14, 28)] + [
        np.mean(history[-7:]), np.mean(history[-28:]), weekday]


def _boost(y, start):
    from xgboost import XGBRegressor

    x = [_lags(y[:i], (start.weekday()+i) % 7) for i in range(28, len(y))]
    model = XGBRegressor(random_state=42, n_jobs=1, n_estimators=80, max_depth=3,
                         learning_rate=0.08, tree_method="hist")
    model.fit(np.asarray(x), y[28:])
    history = list(y)
    for _ in range(H):
        row = _lags(history, (start.weekday()+len(history)) % 7)
        history.append(float(model.predict(np.asarray([row]))[0]))
    return np.array(history[-H:])


def predict(y, start: date, method: str, demand=True):
    y = np.asarray(y, float)
    if not len(y) or not np.isfinite(y).all() or method not in METHODS:
        raise ValueError("Invalid daily series or method.")
    if method == "Naive" or len(y) < 7 or np.ptp(y) == 0:
        p = np.full(H, y[-1])
    elif method == "Weekly naive" or len(y) < 60:
        p = np.resize(y[-7:], H)
    elif method == "Prophet":
        from prophet import Prophet
        model = Prophet(weekly_seasonality=True, yearly_seasonality=False,
                        daily_seasonality=False, uncertainty_samples=0)
        dates = pd.date_range(start, periods=len(y)+H)
        model.fit(pd.DataFrame({"ds": dates[:-H], "y": y}), seed=42)
        p = model.predict(pd.DataFrame({"ds": dates[-H:]}))["yhat"].to_numpy()
    else:
        p = _boost(y, start)
    return np.maximum(0, p) if demand else p


def load_daily(db: sqlite3.Connection, source: str, cutoff: date | None = None) -> tuple:
    """Stream sales into daily totals within the caller's SQLite snapshot."""
    if source not in ("live", "retail_ii"):
        raise ValueError("Unknown forecast source.")
    codes = dict(db.execute("SELECT id,code FROM products WHERE source=?", (source,)))
    # Keep live queries on the product index even with a large workbook installed.
    table = ("items t" if source == "retail_ii" else
             "products p CROSS JOIN items t ON t.product_id=p.id AND p.source='live'")
    sql = f"SELECT date(t.sold_at),t.product_id,t.amount_pence,t.quantity FROM {table} WHERE t.source=?"
    params = (source,)
    if cutoff is not None:
        sql += " AND date(t.sold_at)<=?"
        params += (str(cutoff),)
    net = {}
    by_product = {}
    dates = {}
    for stamp, pid, pence, quantity in db.execute(sql, params):
        day = dates.setdefault(stamp, stamp)  # Share date strings across products.
        net[day] = net.get(day, 0) + pence
        sales = by_product.get(pid)
        if sales is None:
            sales = by_product[pid] = {}
        if quantity > 0:
            sales[day] = sales.get(day, 0) + quantity
    if not net:
        raise ValueError("No sales through cutoff.")
    start = date.fromisoformat(min(net))
    end = cutoff or date.fromisoformat(max(net))
    n = (end-start).days + 1
    offsets = {d: (date.fromisoformat(d)-start).days for d in net}
    revenue, units, products = np.zeros(n), np.zeros(n), {}
    for day, pence in net.items():
        revenue[offsets[day]] = pence / 100
    for pid, sales in by_product.items():
        values = products[codes[pid]] = np.zeros(n)
        for day, sold in sales.items():
            values[offsets[day]] = sold
        units += values
    return start, revenue, units, products


def daily(rows, cutoff):
    """Rows contain date, product code, net pence and positive units sold."""
    start = min((day for day, *_ in rows if day <= cutoff), default=None)
    if start is None:
        raise ValueError("No sales through cutoff.")
    n = (cutoff-start).days + 1
    revenue, units, products = np.zeros(n), np.zeros(n), {}
    for day, code, pence, sold in rows:
        if day > cutoff:
            continue
        i = (day-start).days
        revenue[i] += pence
        units[i] += sold
        if code not in products:
            products[code] = np.zeros(n)
        products[code][i] += sold
    return start, revenue / 100, units, products


def series(data, stop):
    """Rank products by known trailing 90-day unit sales only."""
    _, revenue, units, products = data
    yield "Revenue", None, revenue
    yield "Units", None, units
    volume = {code: y[max(0, stop-90):stop].sum() for code, y in products.items()}
    ranked = sorted((code for code in volume if volume[code] > 0),
                    key=lambda code: (-volume[code], code))
    for code in ranked[:5]:
        yield "Products", code, products[code]


def evaluate(data):
    # Omit the potentially partial final day from validation outcomes.
    start, revenue, _, _ = data
    folds = []
    for offset in (90, 60, 30):
        stop = len(revenue)-1-offset
        if stop < 60:
            continue
        origin = start + (stop-1)*DAY
        print("Validation through", origin, flush=True)
        for target, code, y in series(data, stop):
            for method in METHODS:
                p = predict(y[:stop], start, method, target != "Revenue")
                folds.append(dict(origin=str(origin), target=target, code=code, method=method,
                                  **metrics(y[stop:stop+H], p)))
    means, winners = {}, {}
    for target in TARGETS:
        means[target] = {}
        for method in METHODS:
            group = [r for r in folds if r["target"] == target and r["method"] == method]
            if group:
                means[target][method] = {k: float(np.mean([r[k] for r in group]))
                                         for k in ("MAE", "RMSE", "sMAPE")}
        scores = means[target]
        winners[target] = (min(scores, key=lambda m: scores[m]["MAE"]) if scores else
                           "Weekly naive" if len(revenue) >= 7 else "Naive")
    return folds, means, winners


def build(rows, cutoff):
    return build_daily(daily(rows, cutoff), cutoff)


def build_daily(data: tuple, cutoff: date) -> dict:
    """Backtest and fit on daily series ending at cutoff."""
    start, revenue, _, _ = data
    folds, means, winners = evaluate(data)
    outputs = []
    for target, code, y in series(data, len(revenue)):
        method = winners[target]
        p = predict(y, start, method, target != "Revenue")
        outputs.append(dict(target=target, code=code, method=method, history=y[-60:].tolist(),
                            estimates=p.tolist()))
    return dict(start=str(start), cutoff=str(cutoff), folds=folds, means=means, winners=winners,
                dates=[str(cutoff+i*DAY) for i in range(1, H+1)], outputs=outputs)
