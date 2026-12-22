"""Dashboard and revenue views. Plot only the authorized metric series."""

from datetime import date, datetime, timezone
from html import escape
from itertools import accumulate

import plotly.graph_objects as go
import streamlit as st

from app.components import visuals, world
from app.services.admin import preferences
from app.services import toolbar
from app.components.shell import select_page

from app.services import analytics as stats

CHARTS = list(toolbar.CHARTS)
LABELS = {"revenue": "Net sales", "orders": "Orders", "average": "Avg order value",
          "new": "New customers", "units": "Net units"}
CURRENCY = {"revenue", "average"}


def value(number, key):
    if number is None:
        return "—"
    return f"£{number/100:,.2f}" if key in CURRENCY else f"{number:,}"


def delta(current, prior):
    change = stats.percent(current, prior)
    return None if change is None else f"{change:+.1f}%"


def span(snapshot):
    start, end = snapshot["interval"]
    return start.strftime("%d %b %Y") if start == end else f"{start:%d %b %Y} – {end:%d %b %Y}"


PIE_COLORS = ("#0D9488", "#4079D8", "#9261CE", "#D97706", "#0891B2", "#BA5588", "#609541")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _shares(snapshot, key, period):
    """Combine additive values before converting pence to pounds."""
    if period == "Today":
        labels = ("Day",) if len(snapshot["series"]) == 1 else tuple(
            f"{hour:02}:00–{hour+3:02}:59" for hour in range(0, 24, 4))
    elif period == "Year":
        labels = ("Jan–Mar", "Apr–Jun", "Jul–Sep", "Oct–Dec")
    else:
        labels = WEEKDAYS
    totals = [0] * len(labels)
    for i, point in enumerate(snapshot["series"]):
        if period == "Today":
            index = i // 4
        elif period == "Year":
            index = i // 3
        else:
            index = (snapshot["interval"][0].weekday() + i) % 7
        totals[index] += point[key]
    return [(label, n / 100 if key in CURRENCY else n, color)
            for label, n, color in zip(labels, totals, PIE_COLORS) if n]


def _pie(data, key, compare, period):
    """Each period has its own denominator and shares the same label colors."""
    if key == "average":
        raise ValueError("Average order values cannot be added into a whole.")
    series = [("Current", data["current"])]
    if compare:
        series.append(("Previous", data["previous"]))
    groups = [(name, _shares(snap, key, period)) for name, snap in series]
    if any(n < 0 for _, rows in groups for _, n, _ in rows):
        raise ValueError("Returns made a group negative. Bar shows these values accurately.")
    fig = go.Figure()
    visible = [(name, rows) for name, rows in groups if rows]
    for i, (name, rows) in enumerate(visible):
        labels, values, colors = zip(*rows)
        left, right = (0, 1) if len(visible) == 1 else (i * .52, i * .52 + .48)
        amount = "£%{value:,.2f}" if key in CURRENCY else "%{value:,d}"
        fig.add_pie(labels=labels, values=values, name=name, sort=False,
                    direction="clockwise", domain=dict(x=[left, right]),
                    marker=dict(colors=colors, line=dict(width=1, color="rgba(255,255,255,.6)")),
                    textinfo="percent", textposition="inside", insidetextfont_color="white",
                    hovertemplate="%{label}<br>" + LABELS[key] + " · " + amount +
                                  " · %{percent:.1%}<extra>%{fullData.name}</extra>")
        fig.add_annotation(text=name, x=(left+right)/2, xanchor="center", y=1.1,
                           yanchor="middle", showarrow=False)
    fig.update_layout(height=340, margin=dict(t=35, b=8, l=4, r=4),
                      uniformtext=dict(minsize=11, mode="hide"),
                      legend=dict(orientation="h", x=.5, xanchor="center", y=-.06,
                                  itemclick=False, itemdoubleclick=False))
    return fig


def chart(data, key, style, compare=True, *, cumulative=False, period="Month"):
    """Category positions preserve alignment between shorter and longer months."""
    if (not data["admin"] and key != "units") or key not in LABELS:
        raise PermissionError("Metric unavailable.")
    if style == "Pie":
        return _pie(data, key, compare, period)
    if cumulative and key == "average":
        raise ValueError("Averages cannot be summed.")
    fig = go.Figure()
    for which, color in (("current", "#159F94"), ("previous", "#728AE6")):
        if which == "previous" and not compare:
            break
        snap = data[which]
        values = [pt[key] for pt in snap["series"]]
        if cumulative:
            values = list(accumulate(values))
        if key in CURRENCY:
            values = [n/100 if n is not None else None for n in values]
        tooltip = "£%{y:,.2f}" if key in CURRENCY else "%{y:,d}"
        args = dict(x=snap["labels"], y=values, name=span(snap), marker_color=color,
                    hovertemplate=LABELS[key] + " · " + tooltip + "<extra>%{fullData.name}</extra>")
        if style == "Bar":
            fig.add_bar(**args)
        else:
            fig.add_scatter(**args, mode="lines+markers",
                            line=dict(color=color, width=2.5, shape="linear",
                                      dash="dot" if which == "previous" else "solid"))
    fig.update_layout(height=330, margin=dict(l=0, r=8, t=12, b=0), hovermode="x unified",
                      legend=dict(orientation="h", y=-0.18), barmode="group",
                      xaxis=dict(type="category", showgrid=False),
                      yaxis=dict(tickprefix="£" if key in CURRENCY else "", rangemode="tozero",
                                 gridcolor="rgba(130,150,175,.23)", separatethousands=True))
    return fig


def best_sellers(rows: list[dict]) -> go.Figure:
    """Identify products by code even when names overlap or are unavailable."""
    codes = [escape(str(row["code"])) for row in rows]
    units = [row["units"] for row in rows]
    fig = go.Figure(go.Bar(
        x=units, y=list(range(len(rows))), orientation="h", text=units,
        textposition="outside", cliponaxis=False,
        hovertext=[escape(row.get("name") or str(row["code"])) for row in rows],
        hovertemplate="%{hovertext}<br>%{x:,d} net units<extra></extra>",
        marker_color=["#159F94"] + ["#728AE6"] * (len(rows) - 1)))
    fig.update_layout(
        height=105 + 41 * len(rows), margin=dict(l=0, r=50, t=8, b=0),
        xaxis=dict(title="Net units", rangemode="tozero", separatethousands=True),
        yaxis=dict(autorange="reversed", tickvals=list(range(len(rows))),
                   ticktext=[s if len(s) <= 15 else s[:14] + "…" for s in codes],
                   automargin=True, showgrid=False))
    return fig


def change_bars(data: dict, key: str) -> go.Figure:
    """Compare matching elapsed buckets without inventing missing dates."""
    if key not in LABELS or (not data["admin"] and key != "units"):
        raise PermissionError("Metric unavailable.")
    current, previous = data["current"], data["previous"]
    changes = []
    for left, right in zip(current["series"], previous["series"]):
        a, b = left[key], right[key]
        changes.append(None if a is None or b is None else
                       (a - b) / (100 if key in CURRENCY else 1))
    fig = go.Figure(go.Bar(
        x=current["labels"][:len(changes)], y=changes,
        marker_color=["#DD7948" if n is not None and n < 0 else "#159F94" for n in changes],
        hovertemplate=LABELS[key] + " change · " +
        ("£%{y:+,.2f}" if key in CURRENCY else "%{y:+,d}") + "<extra></extra>"))
    fig.update_layout(height=260, margin=dict(l=0, r=6, t=8, b=0),
                      xaxis=dict(type="category", showgrid=False),
                      yaxis=dict(tickprefix="£" if key in CURRENCY else "",
                                 zeroline=True, zerolinewidth=2, zerolinecolor="#8297AC"))
    return fig


def _finance(current, source, category):
    st.markdown("**Payments and balances**")
    if source != "live":
        st.caption("Workbook payments are unknown. CSV payments are invoice snapshots. "
                   "Only Live shop has dated receipts and open balances.")
    elif category:
        st.caption("Choose all categories to see payments. A payment applies to a whole invoice.")
    else:
        a, b = st.columns(2)
        a.metric("Receipts during period", value(current["receipts"], "revenue"), border=True)
        b.metric("All open balances at period end", value(current["open"], "revenue"), border=True)


def _open(target, source):
    """Carry supported dashboard sources into the chosen destination."""
    key = {"Churn risk": "churn_source", "Forecast": "forecast_source",
           "Inventory insights": "insight_source"}[target]
    st.session_state[key] = source
    select_page(target)


def _comparison(current, previous):
    rows = []
    for key, label in LABELS.items():
        now, prior = current[key], previous[key]
        diff = None if None in (now, prior) else now - prior
        rows.append({"Metric": label, "Current": value(now, key), "Previous": value(prior, key),
                     "Difference": value(diff, key), "Change": delta(now, prior) or "—"})
    st.markdown("**Period comparison**")
    st.dataframe(rows, hide_index=True, width="stretch")


def _performance(engine, token, source, day, period, category, data):
    current = data["current"]
    points = current["series"]
    slot = "months" if period == "Year" else "hours" if period == "Today" and source != "csv" else "days"
    if current["has_data"]:
        measures = [(f"{slot.title()} with orders", sum(p["orders"] > 0 for p in points), len(points)),
                    ("First purchases", current["new"], current["orders"]),
                    (f"{slot.title()} with positive sales", sum(p["revenue"] > 0 for p in points), len(points))]
        visuals.rings([(label, n, total, f"{n:,} of {total:,} " + ("orders" if i == 1 else slot))
                       for i, (label, n, total) in enumerate(measures)])
    if category is not None:
        st.caption("Select all categories to view sales targets.")
        return
    goals = data["targets"]
    start = current["interval"][0]
    with st.expander("Set sales targets"):
        st.caption(f"Full period starting {start} · {stats.SOURCES[source]} · Set zero to disable a target.")
        with st.form(f"targets_{source}_{period}_{start}"):
            a, b, c = st.columns(3)
            sales = a.number_input("Net sales target (£)", 0.0, 1e10, goals.get("revenue", 0)/100, step=0.01)
            orders = b.number_input("Orders target", 0, 10**12, goals.get("orders", 0))
            units = c.number_input("Net units target", 0, 10**12, goals.get("units", 0))
            if st.form_submit_button("Save targets"):
                goals = stats.save_targets(engine, token, source, day, period,
                                           revenue=round(sales*100), orders=orders, units=units)
                st.success("Sales targets saved.")
    if any(goals.values()):
        st.markdown("**Progress toward full-period targets**")
        visuals.bars([(LABELS[k], current[k], target, f"{value(current[k], k)} of {value(target, k)}")
                      for k, target in goals.items() if target])


def render(engine, token, page, defaults=None):
    defaults = defaults or toolbar.DEFAULTS
    revenue = page == "Revenue"
    a, b, c = st.columns([1, 1, 1])
    source = a.selectbox("Source", list(stats.SOURCES), format_func=stats.SOURCES.get)
    today = datetime.now(timezone.utc).date()
    day = b.date_input("App date", preferences(engine, token)["app_date"] if source == "retail_ii" else today,
                       min_value=date(1900, 1, 1), max_value=today, key=f"day_{page}_{source}")
    categories = stats.categories(engine, token, source)
    category = c.selectbox("Category", categories, index=None, placeholder="All categories",
                           disabled=not categories, key=f"category_{page}_{source}")
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    period = a.radio("Period", stats.PERIODS, index=stats.PERIODS.index(defaults["period"]), horizontal=True)
    compare = b.toggle("Compare periods", value=defaults["compare"])
    if source == "retail_ii":
        st.caption("Workbook · 1 Dec 2009 – 9 Dec 2011 · Categories inferred from product descriptions.")
    elif source == "csv":
        st.caption("CSV history · Daily dates only. Product categories are unavailable.")
    if not day:
        st.info("Select an app date.")
        return
    data = stats.report(engine, token, source, day, period, category, page=page)
    current, previous = data["current"], data["previous"]
    st.caption(span(current) + (f"  vs  {span(previous)}" if compare else ""))
    if revenue:
        now, prior = current["revenue"], previous["revenue"]
        figures = [("Net sales", value(now, "revenue"))]
        if compare:
            figures += [("Previous sales", value(prior, "revenue")),
                        ("Change", value(now-prior, "revenue")),
                        ("Change (%)", delta(now, prior) or "—")]
        for col, (label, amount) in zip(st.columns(len(figures)), figures):
            col.metric(label, amount, border=True)
    else:
        keys = ["revenue", "orders", "average", "new", "units"] if data["admin"] else ["units"]
        with st.container(key="sales_summary"):
            st.markdown("**Sales activity**")
            for col, key in zip(st.columns(len(keys)), keys):
                col.metric(LABELS[key], value(current[key], key),
                           delta(current[key], previous[key]) if compare else None, border=True)
    if revenue and compare:
        _comparison(current, previous)
    elif not revenue and data["admin"]:
        _performance(engine, token, source, day, period, category, data)
    if not current["has_data"]:
        st.info("No matching sales in this period. Try another app date, source or category.")
    with st.container(border=True):
        a, b = st.columns(2)
        choices = ["revenue"] if revenue else keys
        key = a.selectbox("Metric", choices, format_func=LABELS.get, disabled=len(choices)==1)
        styles = [s for s in CHARTS if s != "Pie" or key != "average"]
        if key != "average" and len(current["series"]) > 1:
            styles.append("Running total")
        preferred = defaults["chart"] if defaults["chart"] in styles else "Bar"
        style = b.selectbox("Chart", styles, index=styles.index(preferred))
        cumulative = style == "Running total"
        if cumulative:
            st.caption("Each point shows the total since the start of its period, including returns.")
        options = {"displaylogo": False, "displayModeBar": False}
        if style == "Pie":
            try:
                figure = chart(data, key, style, compare, period=period)
            except ValueError as exc:
                st.caption(str(exc))
                figure = chart(data, key, "Bar", compare)
            else:
                group = {"Today": "day" if source == "csv" else "four-hour interval",
                         "Week": "weekday", "Month": "weekday", "Year": "quarter"}[period]
                if figure.data:
                    st.caption(f"{LABELS[key]} share by {group}. Each pie totals 100% of its own period.")
                    if compare and len(figure.data) == 1:
                        st.caption("Only the period with a positive total is shown.")
                elif current["has_data"]:
                    st.caption("No positive total to divide into shares.")
        else:
            figure = chart(data, key, style, compare, cumulative=cumulative)
        if figure.data:
            st.plotly_chart(figure, width="stretch", config=options)
        if compare and current["has_data"] and previous["has_data"]:
            st.markdown(f"**{LABELS[key]} · change from previous period**")
            st.caption("Teal shows an increase. Orange shows a decrease. Each bar compares "
                       "one matching time slot. Unmatched dates and missing averages are omitted.")
            st.plotly_chart(change_bars(data, key), width="stretch", config=options)
    if data["admin"]:
        st.caption("Net sales include refunds. Orders count distinct purchase bills. "
                   "New customers made their first purchase in this source during the period.")
        _finance(current, source, category)
    if not revenue:
        if data["admin"] and source == "retail_ii":
            world.render(engine, token, current["interval"], category)
        sellers, summary = st.columns([3, 2], border=True)
        with sellers:
            st.markdown("**Best sellers by net units**")
            if data["leaders"]:
                st.plotly_chart(best_sellers(data["leaders"]), width="stretch", config=options)
                with st.expander("Product details"):
                    st.dataframe(data["leaders"], hide_index=True, width="stretch")
            else:
                st.caption("No products with positive net units in this period.")
        with summary:
            st.markdown("**Inventory summary**")
            if data["stock"] is None:
                st.caption("Select Live shop to see current stock. Historical files have no stock counts.")
            else:
                for key, label in (("active", "Active items"), ("low", "Low stock"),
                                   ("critical", "Out of stock")):
                    st.metric(label, data["stock"][key], border=True)
                st.caption("Current live inventory, independent of app date.")
        if source == "csv":
            st.caption("Choose Workbook or Live shop for predictions and inventory insights.")
            return
        actions = ["Forecast", "Inventory insights"]
        if data["admin"]:
            actions.insert(0, "Churn risk")
        for col, target in zip(st.columns(len(actions)), actions):
            col.button(f"Open {target.lower()}", key=f"open_{target}", width="stretch",
                       on_click=_open, args=(target, source))
