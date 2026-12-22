"""Inventory planning for active products."""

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


def render(engine, token):
    a, b = st.columns(2)
    source = a.selectbox("Source", ["live", "retail_ii"], key="insight_source",
                         format_func={"live": "Live shop", "retail_ii": "Workbook"}.get)
    demo = source == "retail_ii"
    threshold = b.number_input("Dead stock after days", 1, 3650, 90, disabled=demo)
    simulate = demo and st.toggle("Simulate stock and 7-day lead time")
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
    for col, (key, items) in zip(st.columns(4), filters.items()):
        known = (key in ("All products", "Fast movers") or
                 (key == "Reorder" and any(r["suggested"] is not None for r in rows)) or
                 (key == "Dead stock" and any(r["dead"] is not None for r in rows)))
        col.metric(key, f"{len(items):,}" if known else "Unknown", border=True)
    if data["admin"]:
        for level in "ABC":
            filters["Class " + level] = [r for r in rows if r["abc"] == level]
    a, b = st.columns([1, 2])
    view = a.selectbox("View", list(filters), key=f"stock_view_{source}")
    query = editable(b, "Find product by name or code", "search",
                     saved=(r["name"] for r in filters[view]),
                     placeholder="Choose a product or type to search").strip().casefold()
    matched = [r for r in filters[view]
                if query in r["name"].casefold() or query in r["code"].casefold()]
    if matched:
        indicators = visuals.availability(matched)
        if indicators:
            st.markdown("**Simulated stock availability**" if simulate else "**Stock availability**")
            st.caption("Based on matching products. Each bar excludes missing values.")
            visuals.bars(indicators)
        selected = [_display(r, data["admin"], simulate) for r in matched]
        st.dataframe(selected, width="stretch", hide_index=True, height=390)
    else:
        st.info("No matching products with sufficient data for this view.")
    st.caption("Blank estimates are unavailable. No demand means zero estimated daily units. "
               "New items require seven observed days. Counts are before filtering.")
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
