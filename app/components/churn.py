"""Admin churn review. Recompute only on an explicit refresh."""

import plotly.graph_objects as go
import streamlit as st

from app.components import visuals

from app.services import churn


def _money(pence):
    return f"£{pence / 100:,.2f}"


def _drivers(values, individual):
    keys = sorted(values, key=lambda k: abs(values[k]), reverse=True)[:7][::-1]
    fig = go.Figure(go.Bar(
        y=[k.replace("_", " ").capitalize() for k in keys],
        x=[values[k] for k in keys], orientation="h",
        marker_color=["#c14d32" if individual and values[k] > 0 else "#2465ad" for k in keys],
        text=[format(values[k], "+.3f" if individual else ".3f") for k in keys],
        textposition="auto",
    ))
    fig.update_layout(height=310, margin=dict(l=0, r=12, t=8, b=0),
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
    st.caption("Positive SHAP values raise estimated risk and negative values lower it. "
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
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    source = left.selectbox("Source", list(churn.SOURCES), format_func=churn.SOURCES.get,
                            key="churn_source")
    if right.button("Refresh scores", type="primary", width="stretch"):
        try:
            with st.spinner("Scoring eligible customers…"):
                count = churn.refresh(engine, token, source)
            st.success(f"Saved estimates for {count:,} customers.")
        except ValueError as exc:
            st.error(str(exc))
    data = churn.snapshot(engine, token, source)
    state = data["state"]
    horizon = state.get("horizon", 90) if "version" in state else data["horizon"]
    st.caption(f"Estimated chance of no purchase in the next {horizon} days. "
               "Low below 40% · Medium 40% to 70% · High above 70%. "
               "Bands use unrounded probabilities.")
    st.caption(f"Workbook app date · {data['day']}" if source == "retail_ii" else
               "The model was trained on historical workbook data. Live accuracy is unverified.")
    if not data["ready"]:
        st.warning(f"No local model for {data['horizon']} days. Train or restore a matching model.")
    if data["stale"]:
        st.warning("Saved scores may be stale. Refresh before acting on these estimates.")
    if "version" not in state:
        st.info("No scores saved for this source. Select Refresh scores to get started.")
        return
    st.caption(f"Cutoff {state['cutoff']} · Model {state['version']} · Updated {state['refreshed']}")
    rows = data["rows"]
    if not rows:
        st.info("No eligible customers in this snapshot. Check purchases and refresh.")
        return
    cards = st.columns(4)
    cards[0].metric("Customers", f"{len(rows):,}", border=True)
    for card, level in zip(cards[1:], ("High", "Medium", "Low")):
        card.metric(level + " risk", f"{sum(r['band']==level for r in rows):,}", border=True)
    visuals.rings([(level + " risk", count, len(rows), f"{count:,} of {len(rows):,} scored")
                   for level in ("High", "Medium", "Low")
                   for count in [sum(r["band"] == level for r in rows)]])
    with st.expander("Global SHAP drivers across all eligible customers"):
        st.caption("Largest average effects by magnitude, before search and risk filters.")
        _drivers(data["importance"], False)
    a, b = st.columns([2, 1])
    query = a.text_input("Search by name, code or phone", max_chars=120, key=f"find_{source}")
    level = b.selectbox("Risk band", ["All", "High", "Medium", "Low"])
    found = churn.matches(rows, query, level)
    if not found:
        st.info("No matching customers. Check the source or change the filters.")
        return
    st.dataframe([{"Code": r["code"], "Customer": r["name"], "Band": r["band"],
                   "Risk": f"{r['probability']:.2%}", "Exposure": _money(r["exposure"])}
                  for r in found], hide_index=True, width="stretch", height=245)
    choices = {r["code"]: r for r in found}
    code = st.selectbox("Explain customer", list(choices),
                        format_func=lambda k: f"{k} · {choices[k]['name']}", key=f"why_{source}")
    _detail(choices[code])
