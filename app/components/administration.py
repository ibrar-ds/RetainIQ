"""Local account management, preferences and private support messages."""

from datetime import datetime, timezone
from functools import partial

import streamlit as st
from app.components.shell import PAGES, select_page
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
        st.markdown(":material/insights: **Prediction settings**")
        a, b = st.columns(2)
        horizon = a.number_input("Churn horizon (days)", 1, 365, current["horizon"])
        day = b.date_input("Workbook app date", current["app_date"],
                           min_value=admin.FIRST, max_value=admin.DEMO_DATE)
        st.caption("Changing the horizon requires a matching trained model. Changing the workbook "
                   "date may require new forecasts. Live transactions keep their actual dates.")
        st.divider()
        st.markdown(":material/inventory_2: **New product defaults**")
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
            icon = {"Accounts": "groups", "Active admins": "admin_panel_settings",
                    "Active staff": "badge", "Inactive": "person_off"}[label]
            col.metric(label, n, border=True, icon=f":material/{icon}:", height="stretch")
    st.dataframe([{"Username": u["username"], "Role": u["role"],
                   "Status": "Active" if u["active"] else "Inactive",
                   "Account": "You" if u["id"] == actor else ""} for u in users],
                 hide_index=True, width="stretch", height=min(212, 38 + 35 * len(users)))


def _activity(events: list[dict]) -> None:
    if not events:
        st.info("No activity on this page. Choose an earlier page.")
        return
    term = st.text_input("Search this page by user or action", max_chars=100,
                         icon=":material/search:", placeholder="Username or action").strip().casefold()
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
        with edit.container(border=True, key="account_access"):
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


GUIDE = {
    "Inventory": "Find an item by code or name. Check its stock and expiry date before a sale.",
    "Sales entry": "Choose a customer, add items and check the amount paid before saving the bill.",
    "Inventory insights": "Compare stock cover with lead time to decide which items need restocking.",
    "Forecast": "Choose a product and compare recorded sales with the next 30 days of estimates.",
    "Customers and bills": "Select the right source, then search the customer ledger by name, phone or code.",
    "Churn risk": "Select a risk band and review the reasons behind a customer's score.",
    "Revenue": "Choose a period and compare net sales with the previous period.",
    "Reports": "Check the filtered totals and preview before downloading Excel or CSV.",
    "Users and settings": "Manage accounts, review recent activity or download a private backup.",
}


def _quick_guide(actor: auth.Account) -> None:
    st.subheader("What would you like to do?", anchor=False)
    st.caption("Choose Live shop for your transactions or Workbook for historical examples.")
    with st.container(key="help_tasks"):
        pages = [page for page in GUIDE if page in actor.pages]
        for i in range(0, len(pages), 2):
            for col, page in zip(st.columns(2), pages[i:i+2]):
                with col.container(border=True):
                    st.button(page, key=f"guide_{page}", icon=f":material/{PAGES[page][0]}:",
                              on_click=select_page, args=(page,), width="stretch")
                    st.caption(GUIDE[page])


def _faq(is_admin: bool) -> None:
    questions = {
        "Why is a customer missing?":
            "Check the source and customer code. Workbook customers are separate from Live shop. "
            "Blocked customers are hidden from ordinary searches.",
        "What does lead time mean?":
            "It is the number of days between ordering and receiving stock. For example, "
            "a Monday order delivered on Thursday has a lead time of three days.",
        "Why is stock unknown in Workbook?":
            "The workbook records sales rather than stock counts. Inventory insights can simulate "
            "stock for eligible items. This does not change live quantities.",
        "Why are some estimates unavailable?":
            "Reorder estimates need at least seven days of history and known stock and lead time. "
            "Forecasts need a saved prediction. Ask an Admin to check the latest refresh.",
        "How do I change the theme?":
            "Open the theme button in the top toolbar and choose Default, White or Black.",
        "How do I change my password?":
            "Ask an Admin to reset it under Accounts. Sign in again after the change.",
    }
    if is_admin:
        questions.update({
            "Why does a workbook bill show an unknown balance?":
                "The workbook has no payment history. Unknown means the amount paid cannot be verified.",
            "Why does a report show only 20 rows?":
                "The preview shows up to 20 rows. Excel and CSV include all matching records at download time.",
            "Where are the support messages?":
                "Open Users and settings and choose Local inbox to read the latest 50 submissions.",
        })
    query = st.text_input("Search questions and answers", max_chars=100, icon=":material/search:",
                          placeholder="Try stock, password or forecast").strip().casefold()
    matches = [(q, a) for q, a in questions.items() if query in f"{q} {a}".casefold()]
    if not matches:
        st.info("No matching questions. Try a shorter phrase or open Contact to ask your Admin.")
    elif query:
        st.caption(f"Showing {len(matches)} of {len(questions)} questions")
    for question, answer in matches:
        with st.expander(question, expanded=bool(query)):
            st.write(answer)


def help_center(engine, token):
    actor = auth.require(engine, token, "Help Center")
    guide, faq, about, contact = st.tabs(["Quick guide", "FAQ", "About us", "Contact"])
    with guide:
        _quick_guide(actor)
    with faq:
        _faq(actor.role == "Admin")
    with about:
        st.subheader("RetainIQ", anchor=False)
        st.write("RetainIQ brings sales, inventory and customer retention into one local application.")
        with st.container(border=True):
            st.markdown("**How to use estimates**")
            st.write("Forecasts estimate future demand. Churn scores estimate the chance that a customer "
                     "will make no purchase during the selected period. Review the data and cutoff date "
                     "before acting. RetainIQ never places automatic orders.")
    with contact:
        st.subheader("Contact your Admin", anchor=False)
        mail = contact_mail.enabled()
        if mail:
            st.caption("Your message and reply address will be saved locally and emailed to the Admin. "
                       "Never include passwords.")
        else:
            st.caption("Local Admin inbox only. Email is not configured. Never enter passwords.")
        with st.form("contact_form"):
            left, right = st.columns(2)
            email = left.text_input("Your email", max_chars=254, placeholder="name@example.com")
            subject = editable(right, "Subject", "subject")
            body = st.text_area("Message", max_chars=2000, height=150,
                                placeholder="Which page were you using? What happened?")
            if st.form_submit_button("Save and email Admin" if mail else "Save local message",
                                     type="primary", icon=":material/send:"):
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
    st.button("Back to dashboard", icon=":material/dashboard:", on_click=select_page, args=("Dashboard",))
