"""Dashboard and revenue views. Plot only the authorized metric series."""

from datetime import date, datetime, timezone
from html import escape
from itertools import accumulate

import plotly.graph_objects as go
import streamlit as st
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


def chart(data, key, style, compare=True, *, cumulative=False):
    """Category positions preserve alignment between shorter and longer months."""
    if (not data["admin"] and key != "units") or key not in LABELS:
        raise PermissionError("Metric unavailable.")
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
                            fill="tozeroy" if style == "Area" else None,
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
    if not current["has_data"]:
        st.info("No matching sales in this period. Try another app date, source or category.")
    with st.container(border=True):
        a, b = st.columns(2)
        choices = ["revenue"] if revenue else keys
        key = a.selectbox("Metric", choices, format_func=LABELS.get, disabled=len(choices)==1)
        styles = CHARTS + (["Running total"] if key != "average" and len(current["series"]) > 1 else [])
        style = b.selectbox("Chart", styles, index=styles.index(defaults["chart"]))
        cumulative = style == "Running total"
        if cumulative:
            st.caption("Each point shows the total since the start of its period, including returns.")
        options = {"displaylogo": False, "displayModeBar": False}
        st.plotly_chart(chart(data, key, style, compare, cumulative=cumulative),
                        width="stretch", config=options)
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
