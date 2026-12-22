"""Local account management, preferences and private support messages."""

from datetime import datetime, timezone
from functools import partial

import streamlit as st
from app.components.suggestions import editable

from app.services import admin, auth, contact_mail


def _edit(engine, token, users):
    by_name = {u["username"]: u for u in users}
    name = st.selectbox("Manage account", list(by_name))
    user = by_name[name]
    with st.form(f"account_edit_{user['id']}_{user['role']}_{user['active']}", clear_on_submit=True):
        roles = ["Staff", "Admin"]
        role = st.selectbox("Role", roles, index=roles.index(user["role"]))
        active = st.checkbox("Active", value=bool(user["active"]))
        st.caption("Leave password fields blank to keep the current password. Changes end this user's sessions.")
        password = st.text_input("New password", type="password")
        confirm = st.text_input("Repeat new password", type="password")
        if st.form_submit_button("Update account"):
            try:
                if password != confirm:
                    raise ValueError("Passwords do not match.")
                own = admin.update_user(engine, token, user["id"], role, active, password)
            except ValueError as exc:
                st.error(str(exc))
            else:
                if own:
                    st.session_state.clear()
                    st.session_state.account_changed = True
                else:
                    st.session_state.account_notice = True
                st.rerun()


def _settings(engine, token, current):
    st.caption("Stock and lead time are defaults for new products. Existing products keep their values.")
    with st.form("preferences"):
        a, b = st.columns(2)
        horizon = a.number_input("Churn horizon (days)", 1, 365, current["horizon"])
        day = b.date_input("Workbook app date", current["app_date"],
                           min_value=admin.FIRST, max_value=admin.DEMO_DATE)
        low = a.number_input("Low-stock limit (units)", 0, 1_000_000_000, current["low_stock"])
        lead = b.number_input("Default lead time (days)", 0, 3650, current["lead_days"])
        st.caption("Changing the horizon requires a matching trained model. Changing the workbook "
                   "date may require new forecasts. Live transactions keep their actual dates.")
        if st.form_submit_button("Save settings"):
            try:
                admin.save(engine, token, horizon=horizon, low_stock=low, lead_days=lead, app_date=day)
                st.success("Settings saved. Check prediction freshness before use.")
            except ValueError as exc:
                st.error(str(exc))


def render(engine, token, create_staff):
    users, settings, history, backups, messages = st.tabs(
        ["Accounts", "Preferences", "Activity", "Backup", "Local inbox"])
    with users:
        create_staff(engine, staff=True)
        if st.session_state.pop("account_notice", False):
            st.success("Account updated.")
    with history:
        page = st.number_input("Activity page", 1, 1000000, 1)
    data = admin.overview(engine, token, 50*(page-1))
    with users:
        st.dataframe(data["users"], hide_index=True, width="stretch")
        _edit(engine, token, data["users"])
    with settings:
        _settings(engine, token, data["settings"])
    with history:
        st.caption("Newest events first · 50 per page · UTC")
        st.dataframe(data["events"], hide_index=True, width="stretch")
    with backups:
        st.warning("This unencrypted database contains private records, messages and password hashes. "
                   "Keep it in protected storage. Active sessions and external files are excluded.")
        st.download_button("Download SQLite backup", data=partial(admin.backup, engine, token),
                           file_name=datetime.now(timezone.utc).strftime("retainiq-%Y%m%d-%H%M%SZ.sqlite3"),
                           mime="application/octet-stream", on_click="ignore")
        st.caption("Follow docs/RESTORE.md to verify a separate copy before switching databases.")
    with messages:
        st.caption("Latest 50 local submissions · UTC")
        if data["messages"]:
            st.dataframe(data["messages"], hide_index=True, width="stretch")
        else:
            st.info("No messages yet.")


def help_center(engine, token):
    actor = auth.require(engine, token, "Help Center")
    guide, faq, about, contact = st.tabs(["Quick guide", "FAQ", "About us", "Contact"])
    with guide:
        st.write("1. Open Inventory to check available products and quantities.")
        st.write("2. Use Sales entry for an existing or new customer. Check the bill before saving.")
        st.write("3. Review Dashboard, Forecast and Inventory insights. Choose Live shop for "
                 "current records or Workbook for the historical example.")
        if actor.role == "Admin":
            st.write("4. Use Forecast to refresh predictions, Reports for downloads and "
                     "Users and settings for access, preferences and backups.")
    with faq:
        with st.expander("Why is a customer missing?"):
            st.write("Check the selected source. Historical records and live sales are separate. "
                     "Blocked accounts are hidden from ordinary searches.")
        with st.expander("Why are some estimates unavailable?"):
            st.write("New products need history. Predictions require a compatible offline model "
                     "or forecast. Ask an Admin to check freshness and refresh.")
        with st.expander("How do I change my password?"):
            st.write("Ask an Admin to reset it under Accounts. Sign in again after the change.")
    with about:
        st.write("RetainIQ is a local retail application for sales, inventory and customer retention. "
                 "Its estimates support human decisions. It never places automatic orders.")
    with contact:
        mail = contact_mail.enabled()
        if mail:
            st.caption("Your message and reply address will be saved locally and emailed to the Admin. "
                       "Never include passwords.")
        else:
            st.caption("Local Admin inbox only. Email is not configured. Never enter passwords.")
        with st.form("contact_form"):
            email = st.text_input("Your email", max_chars=254)
            subject = editable(st, "Subject", "subject")
            body = st.text_area("Message", max_chars=2000)
            if st.form_submit_button("Save and email Admin" if mail else "Save local message"):
                try:
                    status = admin.contact(engine, token, email, subject, body)
                    if status == "accepted":
                        st.success("Saved locally. Gmail accepted the notification for sending.")
                    elif status == "failed":
                        st.warning("Saved locally. Email could not be confirmed. Check Gmail settings.")
                    else:
                        st.success("Saved to the local Admin inbox. No email was sent.")
                except ValueError as exc:
                    st.error(str(exc))
    st.button("Back to dashboard", on_click=st.session_state.update, args=({"page": "Dashboard"},))
