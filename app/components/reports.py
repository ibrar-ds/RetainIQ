"""Filtered previews with deferred, independently authorized downloads."""

from datetime import date, timedelta
from functools import partial

import streamlit as st

from app.components import visuals

from app.services import reports
from app.services.analytics import SOURCES
from app.services.admin import preferences


def render(engine, token):
    left, right = st.columns(2)
    kind = left.selectbox("Report", list(reports.HEADERS))
    bills = kind in ("Customer ledger", "Unpaid bills")
    sources = list(SOURCES) if bills or kind == "Sales" else ["retail_ii", "live"]
    source = right.selectbox("Source", sources, format_func=SOURCES.get, key=f"reports_{kind}")
    start = end = None
    if kind != "Inventory":
        field = "target date" if kind == "Forecast" else "cutoff" if kind == "Churn" else "bill date"
        if st.toggle(f"Filter by {field}", key=f"dates_{kind}_{source}"):
            day = preferences(engine, token)["app_date"] if source == "retail_ii" else date.today()
            first = day.replace(day=1)
            if kind == "Forecast":
                first, day = day + timedelta(days=1), day + timedelta(days=30)
            a, b = st.columns(2)
            start = a.date_input("From", first, key=f"from_{kind}_{source}")
            end = b.date_input("Through", day, key=f"to_{kind}_{source}")
    code = ""
    if kind != "Sales":
        label = "Product" if kind in ("Inventory", "Forecast") else "Customer"
        code = st.text_input(label + " code (optional, exact match)", max_chars=120,
                             key=f"code_{kind}_{source}").strip()
    filters = reports.Filters(kind, source, start, end, code)
    if bills and source == "retail_ii":
        st.caption("Workbook payments are unknown. No unpaid balances can be established.")
    elif kind == "Inventory":
        st.caption("Current recorded stock only. Missing stock and costs stay blank.")
    elif kind in ("Forecast", "Churn"):
        st.caption("Latest saved estimates. Refresh stale predictions before using them.")
    elif kind == "Sales":
        st.caption("Daily totals include returns and anonymous sales. No customer details are shown.")
    try:
        rows, indicators = reports.overview(engine, token, filters)
    except ValueError as exc:
        st.error(str(exc))
        return
    if not rows:
        st.info("No matching records. Check the source and filters.")
        return
    if indicators:
        st.markdown(f"**{kind} overview**")
        st.caption("All matching records with known values. Rings are listed from outside to inside.")
        visuals.radial(indicators)
    st.caption("Preview of the first 20 rows. Downloads include all matching records."
               if len(rows) > 20 else f"Matching rows · {len(rows)}")
    st.dataframe([dict(zip(reports.HEADERS[kind], r)) for r in rows[:20]],
                 hide_index=True, width="stretch")
    st.caption("Use Excel to retain leading zeros. Import CSV identifiers as text. "
               "Keep downloaded files private.")
    for col, fmt in zip(st.columns(2), reports.FORMATS):
        name = kind.lower().replace(" ", "_")
        col.download_button("Download Excel" if fmt == "xlsx" else "Download CSV",
                            data=partial(reports.download, engine, token, filters, fmt),
                            file_name=f"retainiq_{source}_{name}.{fmt}", mime=reports.FORMATS[fmt],
                            on_click="ignore", width="stretch")
