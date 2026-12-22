"""Interactive workbook map using local Natural Earth boundaries from world-atlas."""

from functools import lru_cache
import json
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from app.services import geography

METRICS = {"Revenue": "revenue", "Customers": "customers", "Orders": "orders", "Churn risk": "risk"}


@lru_cache(maxsize=1)
def boundaries():
    return json.loads(Path(__file__).with_name("world.geojson").read_text(encoding="utf8"))


def display(row, key):
    v = row[key]
    if v is None:
        return "No score"
    if key == "risk":
        return f"{v:.1f}%"
    return f"£{v/100:,.2f}" if key == "revenue" else f"{v:,}"


def figure(rows, label):
    key = METRICS[label]
    values = [r[key]/100 if key == "revenue" else r[key] for r in rows]
    low = min(0, min(values))
    high = 100 if key == "risk" else max(0, max(values))
    colors = ["#9CE4DF", "#149DAB", "#365BCC", "#743BB5"]
    if low < 0:
        colors = ["#E28B3E", "#F1EEE7", "#168FA7"]
        high = max(abs(low), high)
        low = -high
    trace = go.Choroplethmap(
        geojson=boundaries(), locations=[r["country"] for r in rows],
        z=values, zmin=low, zmax=high or 1, colorscale=colors,
        marker_line_color="#FFFFFF", marker_line_width=0.55,
        text=[display(r, key) + (f" · {r['scored']} scored" if key == "risk" else "") for r in rows],
        hovertemplate="<b>%{location}</b><br>" + label + " · %{text}<extra></extra>",
        colorbar=dict(orientation="h", len=.68, thickness=10, y=-.08,
                      tickprefix="£" if key == "revenue" else "", ticksuffix="%" if key == "risk" else ""))
    names = [f["id"] for f in boundaries()["features"]]
    base = go.Choroplethmap(geojson=boundaries(), locations=names, z=[0]*len(names),
                         colorscale=["#8497AD", "#8497AD"], showscale=False,
                         marker_line_width=.4, marker_line_color="#CBD6E6",
                         marker_opacity=.38, hoverinfo="skip")
    fig = go.Figure([base, trace])
    fig.update_traces(featureidkey="properties.name")
    fig.update_layout(map=dict(style="white-bg",
                               center=dict(lon=3, lat=23), zoom=0.72))
    fig.update_layout(height=440, margin=dict(l=0,r=0,t=0,b=40), paper_bgcolor="rgba(0,0,0,0)",
                      uirevision="workbook-world")
    return fig


def render(engine, token, interval, category):
    with st.container(border=True):
        a, b = st.columns([2, 1], vertical_alignment="bottom")
        a.subheader("World map")
        label = b.selectbox("Map metric", list(METRICS))
        key = METRICS[label]
        rows, state, stale = geography.summary(engine, token, interval, category, key == "risk")
        if key == "risk":
            if not rows:
                st.info("Open Churn risk and refresh Workbook scores to see this map.")
                return
            st.caption(f"Mean saved risk as of {state['cutoff']} for scored buyers in the selected period. "
                       "Changing dates filters buyers without recalculating their scores.")
            if stale:
                st.warning("Saved scores may be stale. Refresh them on Churn risk.")
        else:
            st.caption("Invoice country · Net revenue includes returns. Customers count distinct identified buyers per country.")
        names = {f["id"] for f in boundaries()["features"]}
        rows.sort(key=lambda r: (r[key] is not None, r[key] or 0), reverse=True)
        mapped = [r for r in rows if r["country"] in names and r[key] is not None]
        if mapped:
            st.plotly_chart(figure(mapped, label), width="stretch",
                            config={"displaylogo": False, "displayModeBar": True, "scrollZoom": False})
        else:
            st.info("No mapped values for these filters.")
        if rows:
            st.caption(f"{len(mapped)} of {len(rows)} locations mapped · Zoom with + or − and drag to pan.")
            with st.expander("Country details including unmapped locations"):
                st.dataframe([{"Country": r["country"], label: display(r, key),
                               "Mapped": r in mapped} for r in rows], hide_index=True, width="stretch")
        st.caption("Boundaries · Natural Earth via world-atlas")
