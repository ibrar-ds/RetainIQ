"""Role-aware navigation and responsive layout."""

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
    .stMainBlockContainer {padding-top:3.75rem;max-width:1250px}
    [data-testid="stCaptionContainer"] p {color:#455971}
    [data-testid="stMetricValue"] {font-size:clamp(1.15rem,2vw,1.85rem);overflow-wrap:anywhere}
    [data-testid="stMetricValue"] > div {white-space:normal}
    :is(button,a,input,textarea,select,[role="tab"],[role="combobox"]):focus-visible {
        outline:3px solid #094e99 !important;outline-offset:2px;
    }
    [data-baseweb="tab-list"] {overflow-x:auto;padding:5px}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top:1rem}
    @media (max-width:760px) {
        .stMainBlockContainer {padding:3.75rem 1rem 2rem}
        [data-testid="stSidebar"] button[kind] {min-height:44px !important}
        [data-testid="stMain"] [data-testid="stColumn"] {min-width:100% !important}
        [data-testid="stMain"] button {min-height:44px}
        h1 {overflow-wrap:anywhere}
    }
    [data-testid="stSidebar"] .stVerticalBlock {gap:4px}
    [data-testid="stSidebar"] button[kind] {
        justify-content:flex-start; border:0; border-radius:8px;
        min-height:34px; background:transparent; color:#415269;
    }
    [data-testid="stSidebar"] button[kind] p {font-size:14px}
    [data-testid="stSidebar"] button[kind]:hover {background:#e9eef4}
    [data-testid="stSidebar"] button[kind="primary"] {
        background:#deecfc; color:#104579; font-weight:600; box-shadow:inset 4px 0 #1767b0;
    }
    h1 {font-size:1.8rem}
    </style>
    """)
    with st.sidebar:
        st.markdown("[Skip to page content](#main-content)")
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


def preview(page: str) -> None:
    """Describe upcoming functionality without enabling unimplemented actions."""
    _, step, purpose = PAGES[page]
    with st.container(border=True):
        st.write(purpose)
        st.info(f"Preview only · This feature is planned for Step {step}.")
    st.button("Back to dashboard", on_click=select_page, args=("Dashboard",))
