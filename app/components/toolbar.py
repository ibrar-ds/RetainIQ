"""Quick tools for signed-in users."""

from datetime import date
from html import escape

import streamlit as st

from app.components.shell import select_page
from app.services import toolbar
from app.services.analytics import PERIODS


def _entry(title: str, subtitle: str, critical=False) -> None:
    marker = "urgent" if critical else "normal"
    st.html(f'<div class="riq-entry {marker}"><strong>{escape(title)}</strong>'
            f'<small>{escape(subtitle)}</small></div>')


def _alerts(data):
    st.markdown("**Stock alerts**")
    count = data["count"]
    noun = "product" if count == 1 else "products"
    st.caption(f"Live shop · {count} {noun} · Out of stock first")
    if not count:
        st.text("No stock alerts for your current settings.")
    with st.container(height=300 if count > 4 else "content", border=False, gap=None):
        for item in data["products"]:
            stock = item["stock"]
            label = "Out of stock" if stock == 0 else f"{stock} left · Reorder at {item['reorder_level']}"
            if item["expiry"]:
                when = date.fromisoformat(item["expiry"])
                label += f" · {'Expired' if when < date.today() else 'Expires'} {when:%d %b %Y}"
            _entry(f"{item['code']} · {item['name'] or 'Unnamed product'}", label, stock == 0 or bool(item["expiry"]))
    if count > len(data["products"]):
        st.caption(f"{count - len(data['products'])} more in Inventory")
    st.button("Open inventory", key="quick_inventory", on_click=select_page,
              args=("Inventory",), width="stretch")


def _activity(engine, token, admin):
    st.markdown("**Recent activity**")
    st.caption(("All accounts" if admin else "Your account") + " · Latest 10 events · UTC")
    events = toolbar.recent(engine, token)
    if not events:
        st.text("No recent activity.")
    labels = {"login": "Signed in", "logout": "Signed out", "login_failed": "Sign-in failed",
              "bill_saved": "Sale recorded", "csv_imported": "Sales history imported"}
    with st.container(height=320 if len(events) > 5 else "content", border=False, gap=None):
        for event in events:
            action = event["action"]
            label = labels.get(action, action.replace("_", " ").capitalize())
            _entry(label, f"{event['username'] or 'Unknown'} · {event['recorded_at']}",
                   action.endswith(("_failed", "_denied")))


def _settings(engine, token, admin, defaults):
    st.markdown("**Quick settings**")
    st.caption("Saved for your account across sessions.")
    if st.session_state.pop("toolbar_saved", False):
        st.success("Your defaults were saved.")
    with st.form("toolbar_defaults"):
        period = st.selectbox("Default period", PERIODS, index=PERIODS.index(defaults["period"]))
        chart = st.selectbox("Default chart", toolbar.CHARTS, index=toolbar.CHARTS.index(defaults["chart"]))
        compare = st.toggle("Compare periods by default", defaults["compare"])
        low = st.toggle("Include low-stock alerts", defaults["low"])
        st.caption("Out-of-stock alerts always stay on.")
        if st.form_submit_button("Save my settings", width="stretch"):
            toolbar.save(engine, token, period=period, chart=chart, compare=compare, low=low)
            st.session_state.toolbar_saved = True
            st.rerun()
    if admin:
        st.button("Users and shop settings", key="quick_admin", on_click=select_page,
                  args=("Users and settings",), width="stretch")


def render(engine, token, user) -> dict:
    data = toolbar.summary(engine, token)
    admin = user.role == "Admin"
    with st.container(key="riq_tools", horizontal=True, wrap=False, gap=None, width="content"):
        alerts = st.popover("Alerts", icon=":material/notifications:", key="riq_alerts",
                            on_change="rerun")
        activity = st.popover("Recent activity", icon=":material/history:", key="riq_history",
                              on_change="rerun")
        settings = st.popover("Quick settings", icon=":material/settings:", key="riq_settings",
                              on_change="rerun")
    if data["count"]:
        st.html('<style>.st-key-riq_alerts button::after {content:""; position:absolute; '
                'top:6px; right:6px; height:7px; width:7px; border-radius:50%; background:#F4A52C}</style>')
    if alerts.open:
        with alerts:
            _alerts(data)
    if activity.open:
        with activity:
            _activity(engine, token, admin)
    if settings.open:
        with settings:
            _settings(engine, token, admin, data["settings"])
    return data["settings"]
