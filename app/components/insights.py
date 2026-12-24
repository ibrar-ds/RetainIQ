"""Inventory planning for active products."""

from html import escape

import streamlit as st
from app.components.suggestions import editable

from app.components import visuals

from app.services import insights


def _number(value):
    return None if value is None else round(value, 2)


def _display(r, admin, simulated):
    row = {"Code": r["code"], "Product": r["name"],
           "Demo stock" if simulated else "Stock": r["stock"],
           "Risk": r["risk"], "Suggested units": r["suggested"],
           "Cover days": _number(r["cover"]), "Reorder point": _number(r["point"]),
           "Safety stock": _number(r["safety"]), "Lead demand": _number(r["lead_units"]),
           "Lead days": r["lead"], "Units/day": _number(r["demand"]), "Basis": r["basis"],
           "30d units": r["units"], "Prior 30d": r["previous"],
           "Fast mover": "Yes" if r["fast"] else "No", "Last sale": r["last"],
           "Idle days": r["idle"], "Dead stock": {True: "Yes", False: "No", None: "Unknown"}[r["dead"]]}
    if admin:
        row.update({"ABC": r["abc"] or "Unclassified", "90d net sales (£)": r["net_pence"]/100})
    return row


def _leaders(rows: list[dict], field: str) -> list[dict]:
    """Rank positive quantities, breaking ties by product code."""
    return sorted((r for r in rows if r[field] and r[field] > 0),
                  key=lambda r: (-r[field], r["code"]))[:5]


def _comparison(rows: list[dict], simulated: bool) -> None:
    orders = _leaders(rows, "suggested")
    sales = _leaders(rows, "units")
    if not orders and not sales:
        return
    with st.container(border=True, key="stock_comparison"):
        options = {}
        if orders:
            options["Simulated reorder" if simulated else "Reorder"] = orders
        if sales:
            options["Units sold"] = sales
        view = st.radio("Compare products", list(options), horizontal=True)
        ordering = view != "Units sold"
        leaders = options[view]
        if ordering:
            stock = "Demo stock" if simulated else "In stock"
            st.caption(f"Up to five largest suggested orders · Blue = {stock} · Teal = suggested units")
            limit = max(r["stock"] + r["suggested"] for r in leaders)
        else:
            st.caption("Up to five best sellers · Teal = last 30 days · Blue = prior 30 days")
            limit = max(max(r["units"], r["previous"] or 0) for r in leaders)
        cards = []
        for r in leaders:
            current = r["suggested"] if ordering else r["units"]
            other = r["stock"] if ordering else r["previous"]
            comparison = (f"{stock} · {other:,}" if ordering else
                          "Prior period unavailable" if other is None else f"Prior · {other:,}")
            label = f"Add {current:,}" if ordering else f"{current:,} sold"
            name = r["code"] if r["name"] == r["code"] else f'{r["name"]} · {r["code"]}'
            mode = "stacked" if ordering else "paired"
            cards.append(f"""
                <div class="riq-stock-row">
                  <div><b>{escape(name)}</b><strong>{label}</strong></div>
                  <div class="riq-stock-bars {mode}" aria-hidden="true">
                    <i style="width:{100 * (other or 0) / limit}%"></i>
                    <i style="width:{100 * current / limit}%"></i>
                  </div>
                  <small>{comparison}</small>
                </div>""")
        st.html('<div class="riq-stock-chart">' + "".join(cards) + '</div>')


def render(engine, token):
    controls = st.container(border=True, key="insight_controls")
    a, b = controls.columns(2)
    source = a.selectbox("Source", ["live", "retail_ii"], key="insight_source",
                         format_func={"live": "Live shop", "retail_ii": "Workbook"}.get)
    demo = source == "retail_ii"
    threshold = b.number_input("Dead stock after days", 1, 3650, 90, disabled=demo)
    simulate = demo and controls.toggle("Simulate stock and 7-day lead time")
    data = insights.report(engine, token, source, threshold, simulate)
    rows = data["rows"]
    st.caption(f"As of {data['day']} · Active products · Estimates only. No orders are placed.")
    if demo:
        if simulate:
            st.warning("Simulation only. Eligible items assume 14 days of supply and 7 days to restock.")
        st.info("Workbook has no recorded stock or lead times. Dead stock is unknown.")
    if data["stale"]:
        st.warning("Saved forecast is stale. Using recorded sales where available.")
    if not rows:
        st.info("No active products in this source.")
        return
    filters = {
        "All products": rows,
        "Reorder": [r for r in rows if r["suggested"]],
        "Fast movers": sorted((r for r in rows if r["fast"]), key=lambda r: -r["units"]),
        "Dead stock": [r for r in rows if r["dead"]],
        "Out of stock": [r for r in rows if r["stock"] == 0],
    }
    with st.container(key="inventory_summary"):
        icons = ("inventory_2", "add_shopping_cart", "trending_up", "schedule", "remove_shopping_cart")
        for col, (key, items), icon in zip(st.columns(len(filters)), filters.items(), icons):
            field = {"Reorder": "suggested", "Dead stock": "dead", "Out of stock": "stock"}.get(key)
            known = field is None or any(r[field] is not None for r in rows)
            col.metric(key, f"{len(items):,}" if known else "Unknown", border=True,
                       icon=f":material/{icon}:", height="stretch")
    st.caption("Counts cover all active products before filters. Unknown means no data to assess this group.")
    if data["admin"]:
        for level in "ABC":
            filters["Class " + level] = [r for r in rows if r["abc"] == level]
    a, b = st.container(border=True, key="insight_filters").columns([1, 2])
    view = a.selectbox("View", list(filters), key=f"stock_view_{source}")
    query = editable(b, "Find product by name or code", "search",
                     saved=(r["name"] for r in filters[view]),
                     placeholder="Choose a product or type to search").strip().casefold()
    matched = [r for r in filters[view]
                if query in r["name"].casefold() or query in r["code"].casefold()]
    if matched:
        st.caption(f"Showing {len(matched):,} of {len(rows):,} active products")
        indicators = visuals.availability(matched)
        compare = any(r["suggested"] or r["units"] for r in matched)
        if indicators and compare:
            left, right = st.columns([2, 3])
        else:
            left = right = st
        if indicators:
            with left.container(key="stock_availability"):
                st.markdown("**Simulated stock availability**" if simulate else "**Stock availability**")
                st.caption("Each bar excludes missing values.")
                visuals.bars(indicators)
        if compare:
            with right.container():
                _comparison(matched, simulate)
        st.subheader("Product details", anchor=False)
        selected = [_display(r, data["admin"], simulate) for r in matched]
        st.dataframe(selected, width="stretch", hide_index=True, height=390)
    else:
        st.info("No matching products with sufficient data for this view.")
    st.caption("Blank estimates are unavailable. No demand means zero estimated daily units. "
               "New items require seven observed days.")
    with st.expander("How to read these estimates"):
        st.write("Daily demand uses the latest current product forecast or up to 30 observed days. "
                 "Safety stock uses 1.65 times daily standard deviation times the square root of lead days. "
                 "Reorder point adds this buffer to lead demand. Suggested units round the shortfall up.")
        st.write("Cover divides stock by daily demand. High means cover falls short of lead time. "
                 "Watch means stock is at or below the reorder point. Fast movers rank in the top "
                 "ten by units sold in 30 days. Idle days start at the last sale or first movement.")
        if data["admin"]:
            st.write("ABC groups positive 90-day net sales by cumulative share before each item. "
                     "A starts below 80%, B below 95%, C covers the rest.")
