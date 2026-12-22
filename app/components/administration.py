"""Local account management, preferences and private support messages."""

from datetime import datetime, timezone
from functools import partial

import streamlit as st
from app.components.suggestions import editable

from app.services import admin, auth, contact_mail


def _edit(engine, token, users, actor):
    st.subheader("Account access", anchor=False)
    by_name = {u["username"]: u for u in users}
    name = st.selectbox("Manage account", list(by_name))
    user = by_name[name]
    if user["id"] == actor:
        st.caption("This is your account. Saving changes signs you out.")
    else:
        st.caption("Saving changes ends this user's sessions.")
    with st.form(f"account_edit_{user['id']}_{user['role']}_{user['active']}", clear_on_submit=True):
        roles = ["Staff", "Admin"]
        a, b = st.columns([2, 1], vertical_alignment="center")
        role = a.selectbox("Role", roles, index=roles.index(user["role"]))
        active = b.checkbox("Active", value=bool(user["active"]))
        st.caption("Leave both fields blank to keep the password. New passwords need at least 12 characters.")
        password = st.text_input("New password", type="password")
        confirm = st.text_input("Repeat new password", type="password")
        if st.form_submit_button("Update account", icon=":material/manage_accounts:", width="stretch"):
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
    with st.form("preferences"):
        st.markdown("**Prediction settings**")
        a, b = st.columns(2)
        horizon = a.number_input("Churn horizon (days)", 1, 365, current["horizon"])
        day = b.date_input("Workbook app date", current["app_date"],
                           min_value=admin.FIRST, max_value=admin.DEMO_DATE)
        st.caption("Changing the horizon requires a matching trained model. Changing the workbook "
                   "date may require new forecasts. Live transactions keep their actual dates.")
        st.markdown("**New product defaults**")
        a, b = st.columns(2)
        low = a.number_input("Low-stock limit (units)", 0, 1_000_000_000, current["low_stock"])
        lead = b.number_input("Default lead time (days)", 0, 3650, current["lead_days"])
        st.caption("Existing products keep their values. Lead time is the number of days a supplier takes to deliver.")
        if st.form_submit_button("Save settings", type="primary", icon=":material/save:"):
            try:
                admin.save(engine, token, horizon=horizon, low_stock=low, lead_days=lead, app_date=day)
                st.success("Settings saved. Check prediction freshness before use.")
            except ValueError as exc:
                st.error(str(exc))


def _directory(users: list[dict], actor: int) -> None:
    admins = sum(u["role"] == "Admin" and bool(u["active"]) for u in users)
    staff = sum(u["role"] == "Staff" and bool(u["active"]) for u in users)
    with st.container(key="sales_summary"):
        for col, label, n in zip(st.columns(4), ("Accounts", "Active admins", "Active staff", "Inactive"),
                                 (len(users), admins, staff, len(users) - admins - staff)):
            col.metric(label, n, border=True)
    st.dataframe([{"Username": u["username"], "Role": u["role"],
                   "Status": "Active" if u["active"] else "Inactive",
                   "Account": "You" if u["id"] == actor else ""} for u in users],
                 hide_index=True, width="stretch", height=min(212, 38 + 35 * len(users)))


def _activity(events: list[dict]) -> None:
    if not events:
        st.info("No activity on this page. Choose an earlier page.")
        return
    term = st.text_input("Search this page by user or action", max_chars=100).strip().casefold()
    matches = [r for r in events if term in (r["Actor"] or "").casefold()
               or term in r["Action"].replace("_", " ").casefold() or term in r["Action"].casefold()]
    st.caption(f"Showing {len(matches)} of {len(events)} events on this page · Newest first · UTC")
    if matches:
        st.dataframe(matches, hide_index=True, width="stretch")
    else:
        st.info("No matching events on this page.")


def render(engine, token, create_staff):
    users, settings, history, backups, messages = st.tabs(
        ["Accounts", "Preferences", "Activity", "Backup", "Local inbox"])
    with users:
        overview = st.empty()
        if st.session_state.pop("account_notice", False):
            st.success("Account updated.")
        new, edit = st.columns(2)
        with new:
            create_staff(engine, staff=True)
    with history:
        st.subheader("Activity log", anchor=False)
        page = st.number_input("Activity page", 1, 1000000, 1, help="Up to 50 events per page.")
    data = admin.overview(engine, token, 50*(page-1))
    with users:
        with overview.container():
            _directory(data["users"], data["actor"])
        with edit.container(border=True):
            _edit(engine, token, data["users"], data["actor"])
    with settings:
        _settings(engine, token, data["settings"])
    with history:
        _activity(data["events"])
    with backups:
        st.subheader("SQLite backup", anchor=False)
        st.warning("This unencrypted database contains private records, messages and password hashes. "
                   "Keep it in protected storage. Active sessions and external files are excluded.")
        st.download_button("Download SQLite backup", data=partial(admin.backup, engine, token),
                           icon=":material/download:", type="primary",
                           file_name=datetime.now(timezone.utc).strftime("retainiq-%Y%m%d-%H%M%SZ.sqlite3"),
                           mime="application/octet-stream", on_click="ignore")
        st.caption("Follow docs/RESTORE.md to verify a separate copy before switching databases.")
    with messages:
        st.subheader("Support messages", anchor=False)
        st.caption("Latest 50 local submissions · UTC")
        if data["messages"]:
            inbox = data["messages"]
            index = st.selectbox("Read message", range(len(inbox)), format_func=lambda i:
                                 f"{i+1} · {inbox[i]['Subject']} · {inbox[i]['Sender']} · {inbox[i]['UTC']}")
            with st.container(border=True):
                st.text(f"From {inbox[index]['Sender']} · {inbox[index]['Email']}")
                st.text(inbox[index]["Message"])
            with st.expander("View all recent messages"):
                st.dataframe(inbox, hide_index=True, width="stretch")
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
