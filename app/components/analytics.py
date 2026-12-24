"""Dashboard and revenue views. Plot only the authorized metric series."""

from datetime import date, datetime, timedelta, timezone
from html import escape
from itertools import accumulate

import plotly.graph_objects as go
import streamlit as st

from app.components import visuals, world
from app.services.admin import preferences
from app.services import toolbar
from app.components.shell import PAGES, select_page

from app.services import analytics as stats

CHARTS = list(toolbar.CHARTS)
LABELS = {"revenue": "Net sales", "orders": "Orders", "average": "Avg order value",
          "new": "New customers", "units": "Net units"}
CURRENCY = {"revenue", "average"}
ICONS = {"revenue": "payments", "orders": "shopping_bag", "average": "receipt_long",
         "new": "person_add", "units": "inventory_2"}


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


def _performance(current, source, period):
    points = current["series"]
    slot = "months" if period == "Year" else "hours" if period == "Today" and source != "csv" else "days"
    if current["has_data"]:
        measures = [(f"{slot.title()} with orders", sum(p["orders"] > 0 for p in points), len(points)),
                    ("First purchases", current["new"], current["orders"]),
                    (f"{slot.title()} with positive sales", sum(p["revenue"] > 0 for p in points), len(points))]
        visuals.rings([(label, n, total, f"{n:,} of {total:,} " + ("orders" if i == 1 else slot))
                       for i, (label, n, total) in enumerate(measures)])


def _targets(engine, token, source, day, period, category, data):
    current = data["current"]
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


def _peak(current, key, period):
    """Find the first positive peak in the selected metric's original time slots."""
    points = current["series"]
    if len(points) < 2:
        return None
    high = max((row[key] or 0 for row in points), default=0)
    if high <= 0:
        return None
    matches = [i for i, row in enumerate(points) if row[key] == high]
    i = matches[0]
    start = current["interval"][0]
    if period == "Today":
        when = f"{i:02}:00–{i:02}:59"
    elif period == "Year":
        when = start.replace(month=i+1).strftime("%B %Y")
    else:
        when = (start + timedelta(days=i)).strftime("%a, %d %b")
    if len(matches) > 1:
        when += f" + {len(matches)-1} more"
    return when, value(high, key)


def _jump_to_activity(widget, latest):
    st.session_state[widget] = latest


def render(engine, token, page, defaults=None):
    defaults = defaults or toolbar.DEFAULTS
    revenue = page == "Revenue"
    filters = st.container(key="report_filters", gap="small", border=True)
    a, b, c = filters.columns([1, 1, 1], vertical_alignment="bottom")
    source = a.selectbox("Source", list(stats.SOURCES), format_func=stats.SOURCES.get,
                         help="Workbook covers 1 Dec 2009 to 9 Dec 2011. CSV history stores daily dates only.")
    today = datetime.now(timezone.utc).date()
    day = b.date_input("App date", preferences(engine, token)["app_date"] if source == "retail_ii" else today,
                       min_value=date(1900, 1, 1), max_value=today, key=f"day_{page}_{source}")
    categories = stats.categories(engine, token, source)
    hint = {"retail_ii": "Categories are inferred from product descriptions.",
            "csv": "CSV history does not contain product categories."}.get(source)
    category = c.selectbox("Category", categories, index=None, help=hint,
                           placeholder="Unavailable for CSV" if source == "csv" else "All categories",
                           disabled=not categories, key=f"category_{page}_{source}")
    a, b = filters.columns([2, 1], vertical_alignment="center")
    period = a.segmented_control("Period", stats.PERIODS, default=defaults["period"],
                                 required=True, label_visibility="collapsed")
    compare = b.toggle("Compare periods", value=defaults["compare"])
    if not day:
        st.info("Select an app date.")
        return
    data = stats.report(engine, token, source, day, period, category, page=page,
                        compare=compare, latest_through=today if not revenue else None)
    current, previous = data["current"], data["previous"]
    dates = span(current) + (f"  vs  {span(previous)}" if compare else "")
    if not revenue and not current["has_data"]:
        latest = data["latest"]
        if latest:
            with st.container(key="dashboard_empty", horizontal=True, vertical_alignment="center"):
                st.markdown("**No matching sales in this period.**")
                st.button(f"Latest activity · {latest:%d %b %Y}", icon=":material/event_available:",
                          key="latest_activity", on_click=_jump_to_activity,
                          args=(f"day_{page}_{source}", latest),
                          help="Jump to the latest activity for this source and category.")
        else:
            hint = ("Try All categories." if category else
                    {"live": "Record a sale in Sales entry.",
                     "csv": "Import a file in Sales entry → Historical CSV.",
                     "retail_ii": "Choose Live shop or CSV history to view other sales."}[source])
            st.info(f"No matching sales in {stats.SOURCES[source]}. {hint}")
    with st.container(key="period_heading", horizontal=True, vertical_alignment="center"):
        st.markdown("**Net sales**" if revenue else "**Sales activity**", width="content")
        st.caption(dates, width="content")
    if revenue:
        now = current["revenue"]
        figures = [("Net sales", value(now, "revenue"))]
        if compare:
            prior = previous["revenue"]
            figures += [("Previous sales", value(prior, "revenue")),
                        ("Change", value(now-prior, "revenue")),
                        ("Change (%)", delta(now, prior) or "—")]
        with st.container(key="sales_summary"):
            icons = ("payments", "history", "swap_vert", "percent")
            for col, (label, amount), icon in zip(st.columns(len(figures)), figures, icons):
                col.metric(label, amount, border=True, height="stretch", icon=f":material/{icon}:")
    else:
        keys = list(LABELS) if data["admin"] else ["units"]
        with st.container(key="sales_summary"):
            for col, key in zip(st.columns(len(keys)), keys):
                change = delta(current[key], previous[key]) if compare else None
                flat = change in ("+0.0%", "-0.0%")
                prior = f"Previous period · {value(previous[key], key)}" if compare else None
                col.metric(LABELS[key], value(current[key], key), "0.0%" if flat else change,
                           icon=f":material/{ICONS[key]}:", border=True, height="stretch", help=prior,
                           delta_color="off" if flat else "normal", delta_arrow="off" if flat else "auto")
    if revenue and compare:
        with st.container(border=True, key="revenue_comparison"):
            _comparison(current, previous)
    if revenue and not current["has_data"]:
        st.info("No matching sales in this period. Try another app date, source or category.")
    show_activity = not revenue and data["admin"] and current["has_data"]
    area = st.container(key="sales_analysis")
    if show_activity:
        plot, activity = area.columns([2, 1])
        with activity:
            _performance(current, source, period)
    else:
        plot = area
    options = {"displaylogo": False, "displayModeBar": False}
    if current["has_data"] or (compare and previous["has_data"]):
        with plot.container(border=True, key="sales_plot"):
            key = _sales_chart(data, revenue, period, source, compare, defaults, options)
        if compare and current["has_data"] and previous["has_data"]:
            with st.container(border=True):
                st.markdown(f"**{LABELS[key]} change from previous period**")
                st.caption("Teal shows an increase and orange a decrease. Only matching time slots are compared.")
                st.plotly_chart(change_bars(data, key), width="stretch", config=options)
    if not revenue and data["admin"]:
        _targets(engine, token, source, day, period, category, data)
    _details(engine, token, data, source, category, revenue, options)


def _sales_chart(data, revenue, period, source, compare, defaults, options):
    current = data["current"]
    keys = list(LABELS) if data["admin"] else ["units"]
    a, b = st.columns(2)
    choices = ["revenue"] if revenue else keys
    key = a.selectbox("Metric", choices, format_func=LABELS.get, disabled=len(choices)==1)
    styles = [s for s in CHARTS if s != "Pie" or key != "average"]
    if key != "average" and len(current["series"]) > 1:
        styles.append("Running total")
    preferred = defaults["chart"] if defaults["chart"] in styles else "Bar"
    style = b.selectbox("Chart", styles, index=styles.index(preferred))
    cumulative = style == "Running total"
    peak = _peak(current, key, period) if not revenue and not cumulative else None
    if peak:
        when, amount = peak
        st.html(f'<div class="riq-peak"><span>Peak {LABELS[key].lower()}</span>'
                f'<strong>{amount}</strong><span>{when}</span></div>')
    if cumulative:
        st.caption("Each point shows the total since the start of its period, including returns.")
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
                note = "Only positive periods shown." if compare and len(figure.data) == 1 else "Share of each period."
                st.caption(f"{LABELS[key]} by {group} · {note}")
            elif current["has_data"]:
                st.caption("No positive total to divide into shares.")
    else:
        figure = chart(data, key, style, compare, cumulative=cumulative)
    if figure.data:
        figure.update_layout(height=300, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(figure, width="stretch", config=options)
    return key


def _details(engine, token, data, source, category, revenue, options):
    current = data["current"]
    if data["admin"]:
        st.caption("Net sales include refunds. Orders count distinct purchase bills. "
                   "New customers made their first purchase in this source during the period.")
        if revenue or source == "live":
            _finance(current, source, category)
    if not revenue:
        if data["admin"] and source == "retail_ii":
            world.render(engine, token, current["interval"], category)
        if source == "live":
            sellers, summary = st.columns([3, 2], border=True)
        else:
            sellers = st.container(border=True)
        with sellers:
            st.markdown("**Best sellers by net units**")
            if data["leaders"]:
                st.plotly_chart(best_sellers(data["leaders"]), width="stretch", config=options)
                with st.expander("Product details"):
                    st.dataframe(data["leaders"], hide_index=True, width="stretch")
            else:
                st.caption("No products with positive net units in this period.")
        if source == "live":
            with summary:
                st.markdown("**Inventory summary**")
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
                       icon=f":material/{PAGES[target][0]}:",
                       on_click=_open, args=(target, source))
