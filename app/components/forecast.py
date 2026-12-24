"""Read saved forecasts. Offline training never runs inside Streamlit."""

from datetime import date, timedelta

import plotly.graph_objects as go
import streamlit as st

from app.services import forecast

HELP = {
    "Naive": "Repeats the last recorded day.",
    "Weekly naive": "Repeats the previous seven days in order.",
    "Prophet": "Combines a changing trend with weekly seasonality.",
    "XGBoost": "Uses previous days, rolling averages and weekday to predict one day at a time.",
}


def _amount(value: float, revenue: bool) -> str:
    return f"£{value:,.2f}" if revenue else f"{value:,.1f} units"


def _comparison(item: dict) -> str:
    history = item["history"][-30:]
    if len(history) < 30:
        return f"Only {len(history)} recorded days · No 30-day comparison"
    previous = sum(history)
    amount = _amount(previous, item["target"] == "Revenue")
    label = f"Previous 30 days · {amount}"
    if previous <= 0:
        return label
    change = (sum(item["estimates"]) - previous) / previous
    return f"{label} · {change:+.1%} estimated change"


def _chart(item, dates, cutoff, style):
    history = item["history"]
    past = [date.fromisoformat(cutoff)-timedelta(days=i) for i in reversed(range(len(history)))]
    fig = go.Figure()
    revenue = item["target"] == "Revenue"
    for name, days, values, color in (("Recorded", past, history, "#5284ED"),
                                      ("Estimate", dates, item["estimates"], "#0DACA0")):
        args = dict(x=days, y=values, name=name, marker_color=color,
                    hovertemplate="£%{y:,.2f}" if revenue else "%{y:,.1f} units")
        if style == "Bar":
            fig.add_bar(**args)
        else:
            fig.add_scatter(**args, mode="lines+markers" if len(days) == 1 else "lines",
                            line=dict(color=color, width=3,
                                      dash="dash" if name == "Estimate" else "solid"))
    fig.add_vline(x=cutoff + " 12:00:00", line_dash="dot", line_color="#889AB0")
    fig.update_layout(height=340, margin=dict(l=0, r=10, b=0, t=40),
                      yaxis_title="Net sales (£)" if revenue else "Units",
                      xaxis=dict(type="date", tickformat="%d %b", nticks=5, hoverformat="%d %b %Y"),
                      legend=dict(orientation="h", y=1.16), hovermode="x unified")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def render(engine, token):
    with st.container(horizontal=True, vertical_alignment="bottom", key="forecast_controls", border=True):
        source = st.selectbox("Source", list(forecast.SOURCES), format_func=forecast.SOURCES.get,
                              key="forecast_source")
        data = forecast.snapshot(engine, token, source)
        refresh = data["admin"] and st.button(
            "Refresh Predictions", type="primary", icon=":material/refresh:",
            help="Publish the latest offline forecast and refresh churn scores.")
    if data["admin"]:
        if refresh:
            with st.spinner("Updating forecasts and churn estimates…"):
                for ok, message in forecast.refresh_predictions(engine, token, source):
                    (st.success if ok else st.warning)(message)
            data = forecast.snapshot(engine, token, source)
        with st.expander("How to update forecasts"):
            st.write("Run the command from the project folder after new sales, then refresh here.")
            st.code(r".\.venv\Scripts\python.exe -m app.ml.train_forecast --source " + source)
    if not data["series"]:
        st.info("No saved forecast for this source. An Admin can publish predictions.")
        return
    if data["stale"]:
        st.warning("Last saved forecast shown. Source data or predictions may be out of date.")
    dates = data["dates"]
    version = f" · Version {data['version']}" if data["admin"] else ""
    st.caption(f"30-day estimates · {dates[0]} to {dates[-1]}{version}")
    if not data["validated"]:
        st.warning("Short history. Baseline only, without a validation period.")
    if source == "retail_ii" and data["cutoff"] == "2011-12-09":
        st.caption("The final workbook day ends at 12:50. Partial totals can affect estimates.")
    products = [r for r in data["series"] if r["target"] == "Products"]
    totals = [r for r in data["series"] if r["target"] != "Products"]
    with st.container(key="forecast_summary"):
        for col, item in zip(st.columns(len(totals)), totals):
            total = sum(item["estimates"])
            with col.container(border=True):
                if item["target"] == "Revenue":
                    st.metric("Estimated net sales", f"£{total:,.2f}", icon=":material/payments:")
                else:
                    st.metric("Estimated units sold", f"{total:,.1f}", icon=":material/inventory_2:")
                st.caption(_comparison(item))
    labels = {r["target"]: r for r in totals}
    labels.update({f"{r['code']} · {r['name']}": r for r in products})
    with st.container(border=True, key="forecast_chart"):
        a, b = st.columns([3, 1.5])
        item = labels[a.selectbox("Daily history and estimates", list(labels))]
        style = b.radio("Chart", ["Line", "Bar"], horizontal=True)
        estimates = item["estimates"]
        revenue = item["target"] == "Revenue"
        peak = max(estimates)
        summary = f"Daily average · {_amount(sum(estimates)/len(estimates), revenue)}"
        if peak == min(estimates):
            summary += " · Same estimate every day"
        else:
            summary += f" · First peak · {_amount(peak, revenue)} on {dates[estimates.index(peak)]}"
        with st.container(key="forecast_result"):
            st.caption(summary)
        _chart(item, dates, data["cutoff"], style)
        if data["admin"]:
            st.caption(f"{item['method']} · {HELP[item['method']]}")
        st.caption("Missing days count as zero. No validated uncertainty interval is available.")
    with st.expander("All 30 daily estimates"):
        st.dataframe([{"Date": d, "Estimate": v} for d, v in zip(dates, item["estimates"])],
                     hide_index=True, width="stretch")
    if products:
        st.subheader("Product direction", anchor=False)
        st.caption("Top products by units sold over 90 days. Bars compare estimated units. "
                   "Direction requires 30 days of history. Product and overall estimates are independent.")
        table = []
        for r in sorted(products, key=lambda s: -s["change"]):
            delta = round(r["change"], 1) if len(r["history"]) >= 30 else None
            table.append({"Code": r["code"], "Product": r["name"],
                          "Previous units": sum(r["history"][-30:]) if delta is not None else None,
                          "Estimated units": round(sum(r["estimates"]), 1),
                          "Change": delta, "Direction": "Short history" if delta is None else
                          "Rising" if delta > 0 else
                          "Falling" if delta < 0 else "Flat"})
        maximum = max(1, max(row["Estimated units"] for row in table))
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Estimated units": st.column_config.ProgressColumn(
                "Estimated units", min_value=0, max_value=maximum, format="%.1f"),
        })
