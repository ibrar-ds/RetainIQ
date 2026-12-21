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


def _chart(item, dates, cutoff):
    history = item["history"]
    past = [date.fromisoformat(cutoff)-timedelta(days=i) for i in reversed(range(len(history)))]
    fig = go.Figure()
    fig.add_scatter(x=past, y=history, name="Recorded", mode="lines", line_color="#2268b5")
    fig.add_scatter(x=dates, y=item["estimates"], name="Estimate", mode="lines",
                    line=dict(color="#b85216", dash="dash"))
    fig.update_layout(height=340, margin=dict(l=0, r=10, b=0, t=30),
                      yaxis_title="Net sales (£)" if item["target"] == "Revenue" else "Units",
                      legend=dict(orientation="h", y=1.12), hovermode="x unified")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def render(engine, token):
    source = st.selectbox("Source", list(forecast.SOURCES), format_func=forecast.SOURCES.get,
                          key="forecast_source")
    data = forecast.snapshot(engine, token, source)
    if data["admin"]:
        if st.button("Refresh Predictions", type="primary",
                     help="Publish the latest offline forecast and refresh churn scores."):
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
    for col, item in zip(st.columns(len(totals)), totals):
        total = sum(item["estimates"])
        if item["target"] == "Revenue":
            col.metric("Estimated net sales", f"£{total:,.2f}", border=True)
        else:
            col.metric("Estimated units sold", f"{total:,.1f}", border=True)
    labels = {r["target"]: r for r in totals}
    labels.update({f"{r['code']} · {r['name']}": r for r in products})
    item = labels[st.selectbox("Daily history and estimates", list(labels))]
    _chart(item, dates, data["cutoff"])
    if data["admin"]:
        st.caption(f"{item['method']} · {HELP[item['method']]}")
    st.caption("Missing days count as zero. No validated uncertainty interval is available.")
    with st.expander("All 30 daily estimates"):
        st.dataframe([{"Date": d, "Estimate": v} for d, v in zip(dates, item["estimates"])],
                     hide_index=True, width="stretch")
    if products:
        st.subheader("Product direction")
        st.caption("Top products by units sold over 90 days. Next 30 days compared with the "
                   "previous 30. A shorter history can understate earlier demand.")
        table = []
        for r in sorted(products, key=lambda s: -s["change"]):
            delta = round(r["change"], 1)
            table.append({"Code": r["code"], "Product": r["name"],
                          "Previous units": sum(r["history"][-30:]),
                          "Estimated units": round(sum(r["estimates"]), 1),
                          "Change": delta, "Direction": "Rising" if delta > 0 else
                          "Falling" if delta < 0 else "Flat"})
        st.dataframe(table, hide_index=True, width="stretch")
