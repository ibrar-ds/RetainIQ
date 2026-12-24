"""Admin churn review. Recompute only on an explicit refresh."""

from collections import Counter

import plotly.graph_objects as go
import streamlit as st

from app.components import visuals

from app.services import churn


FEATURE_LABELS = {
    "recency_days": "Days since last order", "frequency": "Order count",
    "monetary_pence": "Net spend", "avg_order_pence": "Average order value",
    "tenure_days": "Days since first order", "mean_gap_days": "Average gap (days)",
    "last_gap_days": "Latest gap (days)", "gap_change_days": "Gap change (days)",
    "recent_pence": "Last 90 days’ spend", "prior_pence": "Prior 90 days’ spend",
    "spend_change_pence": "90-day spend change", "trailing_year_pence": "12-month spend",
    "distinct_products": "Unique products", "category_count": "Categories",
    "avg_basket_units": "Units per order", "refund_pence": "Refund value",
}


def _overview(rows: list[dict]) -> None:
    counts = Counter(row["band"] for row in rows)
    with st.container(key="churn_overview"):
        total, bands = st.columns([1, 4], vertical_alignment="center")
        total.metric("Customers", f"{len(rows):,}", border=True, icon=":material/groups:")
        with bands:
            visuals.rings([
                (f"{level} risk", counts[level], len(rows), f"{counts[level]:,} · {interval}")
                for level, interval in (("High", "Above 70%"), ("Medium", "40–70%"),
                                        ("Low", "Below 40%"))
            ])


def _money(pence):
    return f"£{pence / 100:,.2f}"


def _drivers(values, individual):
    keys = sorted(values, key=lambda k: abs(values[k]), reverse=True)[:7][::-1]
    fig = go.Figure(go.Bar(
        y=[FEATURE_LABELS.get(k, k.replace("_", " ").capitalize()) for k in keys],
        x=[values[k] for k in keys], orientation="h",
        marker_color=[("#E48C35" if values[k] > 0 else "#0DACA0") if individual
                      else "#5284ED" for k in keys],
        marker_cornerradius=5,
        hovertemplate="%{y}<br>%{text} log odds<extra></extra>",
        text=[format(values[k], "+.3f" if individual else ".3f") for k in keys],
        textposition="auto",
    ))
    fig.update_layout(height=310, margin=dict(l=0, r=12, t=8, b=0), bargap=.35,
                      yaxis_automargin=True,
                      xaxis_title="Signed log odds" if individual else "Mean absolute log odds")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def _detail(row):
    a, b, c = st.columns(3)
    a.metric(f"{row['band']} risk", f"{row['probability']:.2%}", border=True)
    b.metric("12-month net spend", _money(row["spend"]), border=True)
    c.metric("Estimated exposure", _money(row["exposure"]), border=True)
    st.info(churn.ADVICE[row["band"]])
    st.caption("Exposure multiplies risk by trailing 12-month net spend, including refunds. "
               "This is an estimate. No customer is contacted.")
    st.markdown("**What influenced this score?**")
    st.caption("Positive SHAP values (amber) raise estimated risk and negative values (teal) lower it. "
               "Values are in log odds relative to the training average. "
               "These associations do not establish causes.")
    _drivers(row["shap"], True)
    with st.expander("All contributions and calculation"):
        total = sum(row["shap"].values())
        st.text(f"Baseline {row['base']:.5f} + contributions ({total:+.5f}) "
                f"= {row['base']+total:.5f} log odds")
        st.caption("The logistic function converts the sum to the displayed probability.")
        st.dataframe([{"Feature": k, "SHAP (log odds)": v} for k, v in row["shap"].items()],
                     hide_index=True, width="stretch")


def render(engine, token):
    left, right = st.container(border=True, key="risk_controls").columns(
        [3, 1.3], vertical_alignment="bottom")
    source = left.selectbox("Source", list(churn.SOURCES), format_func=churn.SOURCES.get,
                            key="churn_source")
    if right.button("Refresh scores", icon=":material/refresh:", type="primary", width="stretch"):
        try:
            with st.spinner("Scoring eligible customers…"):
                count = churn.refresh(engine, token, source)
            st.success(f"Saved estimates for {count:,} customers.")
        except ValueError as exc:
            st.error(str(exc))
    data = churn.snapshot(engine, token, source)
    state = data["state"]
    horizon = state.get("horizon", 90) if "version" in state else data["horizon"]
    context = (f"Workbook app date · {data['day']}" if source == "retail_ii" else
               "The model was trained on historical workbook data. Live accuracy is unverified.")
    st.caption(f"Chance of no purchase in the next {horizon} days. {context}")
    if not data["ready"]:
        st.warning(f"No local model for {data['horizon']} days. Train or restore a matching model.")
    if data["stale"]:
        st.warning("Saved scores may be stale. Refresh before acting on these estimates.")
    if "version" not in state:
        st.info("No scores saved for this source. Select Refresh scores to get started.")
        return
    rows = data["rows"]
    if not rows:
        st.info("No eligible customers in this snapshot. Check purchases and refresh.")
        return
    _overview(rows)
    st.caption(f"Bands use unrounded scores · Cutoff {state['cutoff']} · Updated {state['refreshed']}")
    with st.expander("Global SHAP drivers across all eligible customers"):
        st.caption(f"Model {state['version']}")
        st.caption("Largest average effects by magnitude, before search and risk filters.")
        _drivers(data["importance"], False)
    st.subheader("Customer review", anchor=False)
    a, b = st.container(border=True, key="risk_filters").columns([2, 1])
    query = a.text_input("Search by name, code or phone", max_chars=120, key=f"find_{source}",
                         icon=":material/search:", placeholder="Find a customer")
    level = b.selectbox("Risk band", ["All", "High", "Medium", "Low"])
    found = churn.matches(rows, query, level)
    if not found:
        st.info("No matching customers. Check the source or change the filters.")
        return
    exposure = sum(r["exposure"] for r in found)
    with st.container(key="risk_result", horizontal=True, vertical_alignment="center"):
        st.caption(f"Showing {len(found):,} of {len(rows):,} customers")
        st.markdown(f"Estimated exposure **{_money(exposure)}**", width="content")
    st.dataframe([{"Code": r["code"], "Customer": r["name"], "Band": r["band"],
                   "Risk": f"{r['probability']:.2%}", "Exposure": _money(r["exposure"])}
                  for r in found], hide_index=True, width="stretch", height=245)
    choices = {r["code"]: r for r in found}
    with st.container(border=True, key="churn_detail"):
        code = st.selectbox("Explain customer", list(choices),
                            format_func=lambda k: f"{k} · {choices[k]['name']}", key=f"why_{source}")
        _detail(choices[code])
