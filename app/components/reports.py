"""Filtered previews with deferred, independently authorized downloads."""

from datetime import date, timedelta
from functools import partial

import streamlit as st

from app.components import visuals

from app.services import reports
from app.services.analytics import SOURCES
from app.services.admin import preferences


def _filters(engine, token) -> reports.Filters:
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
    if bills and source == "retail_ii":
        st.caption("Workbook payments are unknown. No unpaid balances can be established.")
    elif kind == "Inventory":
        st.caption("Current recorded stock only. Missing stock and costs stay blank.")
    elif kind in ("Forecast", "Churn"):
        st.caption("Latest saved estimates. Refresh stale predictions before using them.")
    elif kind == "Sales":
        st.caption("Daily totals include returns and anonymous sales. No customer details are shown.")
    return reports.Filters(kind, source, start, end, code)


def _format(label: str, value) -> str:
    if label in {"Net sales", "Net purchases", "Paid", "Balance", "Estimated exposure", "Estimated sales"}:
        return f"£{value:,.2f}"
    if label in {"Estimated units", "Product units"}:
        return f"{value:,.1f}"
    return f"{value:,}"


def render(engine, token):
    with st.container(border=True, key="export_filters"):
        st.markdown(":material/tune: **Report filters**")
        filters = _filters(engine, token)
    kind, source = filters.report, filters.source
    try:
        result = reports.summary(engine, token, filters)
    except ValueError as exc:
        st.error(str(exc))
        return
    rows = result.rows
    if not rows:
        hint = "Check the source and filters."
        if kind == "Unpaid bills" and source == "retail_ii":
            hint = "Choose Live shop or CSV history to review recorded balances."
        elif kind in ("Forecast", "Churn"):
            hint = "Check your filters and confirm predictions are saved for this source."
        st.info(f"No matching records. {hint}")
        return
    if (kind == "Forecast" and rows[0][3]) or (kind == "Churn" and rows[0][2]):
        st.warning("These saved predictions may be stale. Refresh them before making decisions.")
    st.subheader(f"{kind} overview", anchor=False)
    metrics = {"Matching rows": result.count, **result.totals}
    with st.container(key="sales_summary"):
        for col, (label, value) in zip(st.columns(len(metrics)), metrics.items()):
            col.metric(label, _format(label, value), border=True, height="stretch")
    if result.indicators:
        with st.expander("Breakdown across all matching records"):
            st.caption("Each ring excludes unknown values. Read from outside to inside.")
            visuals.radial(result.indicators)
    with st.container(border=True, key="report_preview"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.subheader("Preview", anchor=False, width="stretch")
            for fmt in reports.FORMATS:
                name = kind.lower().replace(" ", "_")
                st.download_button("Download Excel" if fmt == "xlsx" else "Download CSV",
                                   icon=":material/table_view:" if fmt == "xlsx" else ":material/download:",
                                   data=partial(reports.download, engine, token, filters, fmt),
                                   file_name=f"retainiq_{source}_{name}.{fmt}", mime=reports.FORMATS[fmt],
                                   on_click="ignore", type="primary" if fmt == "xlsx" else "secondary")
        st.caption(f"{SOURCES[source]} · Showing {min(20, result.count)} of {result.count:,} rows. "
                   "Downloads include all matching records at download time.")
        st.dataframe([dict(zip(reports.HEADERS[kind], r)) for r in rows[:20]],
                     hide_index=True, width="stretch")
        st.caption("Use Excel to retain leading zeros. Import CSV identifiers as text. "
                   "Keep downloaded files private.")
