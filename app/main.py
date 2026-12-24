"""Local Streamlit entry point. Cache only the database connection pool."""

from pathlib import Path

import streamlit as st
from sqlalchemy.engine import Engine

from app.components import administration, analytics, churn, customers, forecast, insights, inventory, reports, sales
from app.components import toolbar
from app.components.shell import appearance, brand, navigation, page_header, preview
from app.config import workbook_path
from app.db import database
from app.services import auth
from app.services.workspace import workbook_status


@st.cache_resource
def connect(path: Path, schema_version: int) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = database.engine_for(path)
    database.migrate(engine)
    return engine


def account_form(engine: Engine, *, staff: bool = False) -> None:
    """Local bootstrap, sign-in and Admin-only Staff creation."""
    setup = not staff and auth.needs_setup(engine)
    creating = setup or staff
    title = "Create Staff account" if staff else "Create first Admin" if setup else "Sign in"
    with st.container(border=True, key="staff_panel" if staff else "access_panel"):
        st.subheader(title)
        if creating:
            st.caption("Choose a unique username and a password of at least 12 characters.")
        with st.form("staff" if staff else "access", clear_on_submit=True, border=False):
            name = st.text_input("Username", max_chars=40, icon=":material/person:")
            password = st.text_input("Password", type="password", icon=":material/lock:")
            if creating:
                confirm = st.text_input("Confirm password", type="password", icon=":material/lock:")
            if not st.form_submit_button(title, type="primary", width="stretch"):
                return
        try:
            if creating and password != confirm:
                raise ValueError("Passwords do not match.")
            if staff:
                auth.create_staff(engine, st.session_state.token, name, password)
                st.success("Staff account created.")
            elif setup:
                auth.create_admin(engine, name, password)
                st.session_state.clear()
                st.session_state.created = True
                st.rerun()
            else:
                token = auth.login(engine, name, password)
                if token:
                    st.session_state.clear()
                    st.session_state.token = token
                    st.rerun()
                st.error("Sign-in failed. Check your username and password.")
        except ValueError as exc:
            st.error(str(exc))
        except PermissionError:
            st.error("Access denied. Reload and sign in again.")


@st.dialog("Sign out of RetainIQ?", icon=":material/logout:")
def confirm_sign_out(engine: Engine, token: str) -> None:
    st.write("Are you sure you want to sign out? Any unsaved changes will be lost.")
    cancel, confirm = st.columns(2)
    if cancel.button("Cancel", key="cancel_logout", width="stretch"):
        st.rerun()
    if confirm.button("Yes, sign out", key="confirm_logout", type="primary", width="stretch"):
        auth.logout(engine, token)
        st.session_state.clear()
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="RetainIQ", page_icon=":material/trending_up:", layout="wide")
    appearance()
    engine = connect(database.DATABASE, len(database.MIGRATIONS))
    token = st.session_state.get("token")
    if not token:
        with st.container(key="sign_in"):
            brand()
            st.caption("Retention and revenue intelligence")
            if st.session_state.pop("created", False):
                st.success("Admin account created. Sign in to continue.")
            if st.session_state.pop("account_changed", False):
                st.info("Account updated. Sign in again.")
            account_form(engine)
        return
    page = st.session_state.get("page", "Dashboard")
    try:
        user = auth.require(engine, token, page)
        defaults = toolbar.render(engine, token, user)
    except PermissionError:
        auth.logout(engine, token)
        st.session_state.clear()
        st.rerun()
    status = workbook_status(workbook_path()) if user.role == "Admin" else ""
    navigation(user, status)
    if st.session_state.get("logout"):
        confirm_sign_out(engine, token)
    page_header(page)
    if page != "Sales entry":
        st.session_state.pop("receipt", None)
        st.session_state.pop("sale_request", None)
    if page in ("Dashboard", "Revenue"):
        analytics.render(engine, token, page, defaults)
    elif page == "Reports":
        reports.render(engine, token)
    elif page == "Inventory insights":
        insights.render(engine, token)
    elif page == "Forecast":
        forecast.render(engine, token)
    elif page == "Churn risk":
        churn.render(engine, token)
    elif page == "Inventory":
        inventory.render(engine, token, user.role == "Admin")
    elif page == "Sales entry":
        sales.render(engine, token)
    elif page == "Customers and bills":
        customers.render(engine, token)
    elif page == "Users and settings":
        administration.render(engine, token, account_form)
        st.button("Back to dashboard", icon=":material/dashboard:", on_click=st.session_state.update,
                  args=({"page": "Dashboard"},))
    elif page == "Help Center":
        administration.help_center(engine, token)
    else:
        preview(page)


if __name__ == "__main__":
    main()
