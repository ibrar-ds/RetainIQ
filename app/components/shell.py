"""Read-only navigation and empty states for the foundation release."""

import streamlit as st

from app.services.auth import Account

# Keep the prototype order. Page labels also serve as stable session values.
PAGES = {
    "Dashboard": ("dashboard", "10", "Compare sales and customer activity."),
    "Inventory": ("inventory_2", "07", "Manage products, stock levels and reorder alerts."),
    "Sales entry": ("shopping_cart", "08", "Create bills, record payments and import sales."),
    "Revenue": ("payments", "10", "Compare revenue with the previous period."),
    "Churn risk": ("person_alert", "13", "Review estimated risk and its main drivers."),
    "Customers and bills": ("receipt_long", "09", "Find customers, bills and balances."),
    "Forecast": ("trending_up", "14", "Explore the next 30 days of estimated demand."),
    "Inventory insights": ("fact_check", "15", "Review reorder needs and slow-moving items."),
    "Reports": ("description", "16", "Export filtered reports to CSV or Excel."),
    "Users and settings": ("settings", "17", "Manage access, backups and shop settings."),
    "Help Center": ("help", "17", "Read the quick guide and common questions."),
}


def select_page(name: str) -> None:
    st.session_state.page = name


def navigation(user: Account, status: str) -> str:
    """Render one active page using native keyboard-accessible buttons."""
    current = st.session_state.setdefault("page", "Dashboard")
    st.html("""
    <style>
    .stMainBlockContainer {padding-top:4rem;max-width:1250px}
    [data-testid="stSidebar"] .stVerticalBlock {gap:4px}
    [data-testid="stSidebar"] button[kind] {
        justify-content:flex-start; border:0; border-radius:8px;
        min-height:34px; background:transparent; color:#415269;
    }
    [data-testid="stSidebar"] button[kind] p {font-size:14px}
    [data-testid="stSidebar"] button[kind]:hover {background:#e9eef4}
    [data-testid="stSidebar"] button[kind="primary"] {
        background:#deecfc; color:#145597; font-weight:600;
    }
    h1 {font-size:1.8rem}
    </style>
    """)
    with st.sidebar:
        st.markdown("### :blue[:material/trending_up:] RetainIQ")
        st.caption("Retention and revenue intelligence")
        st.divider()
        for name, (icon, _, _) in PAGES.items():
            if name not in user.pages:
                continue
            st.button(
                name, icon=f":material/{icon}:", width="stretch",
                type="primary" if current == name else "secondary",
                on_click=select_page, args=(name,), key=f"nav_{name}",
            )
        st.divider()
        st.text(f"{user.username} · {user.role}")
        if user.role == "Admin":
            st.caption(status)
        st.button("Sign out", icon=":material/logout:", key="logout", width="stretch")
    return current


def dashboard(user: Account) -> None:
    """Never present absent measurements as zero or fabricated sales."""
    st.caption("Preview only · Analytics are planned for Step 10.")
    if user.role == "Staff":
        for column, label in zip(st.columns(3), ("Units sold", "Low stock", "Expected units")):
            column.metric(label, "—", border=True)
        st.info("Quantity summaries will appear when inventory and analytics are ready.")
        return
    period = st.segmented_control(
        "Period", ["Today", "Week", "Month", "Year"], default="Today",
        selection_mode="single",
    )
    metrics = ("Revenue", "Orders", "Avg order value", "New customers")
    for column, label in zip(st.columns(4), metrics):
        column.metric(label, "—", border=True)
    with st.container(border=True):
        st.markdown(f"**Sales activity · {period or 'All periods'}**")
        st.info("Sales metrics are not connected yet.")

    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown("**Customer churn**")
        st.caption("Awaiting customer history and a trained model.")
    with right.container(border=True):
        st.markdown("**Stock health**")
        st.caption("Awaiting product and stock records.")


def preview(page: str) -> None:
    """Describe upcoming functionality without enabling unimplemented actions."""
    _, step, purpose = PAGES[page]
    with st.container(border=True):
        st.write(purpose)
        st.info(f"Preview only · This feature is planned for Step {step}.")
    st.button("Back to dashboard", on_click=select_page, args=("Dashboard",))
