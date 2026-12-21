"""Role-aware navigation and responsive layout."""

from pathlib import Path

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


def appearance() -> None:
    """Keep native theme handling for charts, dialogs, controls and grids."""
    st.html(Path(__file__).with_name("theme.html"), unsafe_allow_javascript=True)
    st.html("""
    <style>
    .stMainBlockContainer {padding-top:3.75rem;max-width:1250px}
    [data-testid="stMain"] h1 {
        font-size:clamp(1.8rem,3vw,2.55rem); letter-spacing:-.035em;
        padding-bottom:.4rem; line-height:1.15;
    }
    [data-testid="stHeader"] {box-shadow:0 1px 0 #8297AC33}
    [data-testid="stMetric"], [data-testid="stForm"] {
        background:#162538; box-shadow:0 3px 10px #07152516; border-radius:10px;
    }
    html[data-riq="White"] [data-testid="stMain"] {background:#F5F8FC}
    html[data-riq="White"] :is([data-testid="stMetric"], [data-testid="stForm"],
        [data-testid="stVerticalBlockBorderWrapper"]) {background:white}
    [data-testid="stMetric"] {padding:.5rem}
    .st-key-sales_summary [data-testid="stMetric"] {padding:.4rem; container-type:inline-size}
    .st-key-sales_summary [data-testid="stMetricValue"] {
        font-size:clamp(1rem,14cqw,1.8rem); font-weight:600;
    }
    .st-key-sales_summary [data-testid="stMetricValue"] {color:#73BAFF}
    .st-key-sales_summary [data-testid="stColumn"]:nth-child(even) [data-testid="stMetricValue"] {
        color:#50D9B6;
    }
    html[data-riq="White"] .st-key-sales_summary [data-testid="stMetricValue"] {color:#1263B7}
    html[data-riq="White"] .st-key-sales_summary [data-testid="stColumn"]:nth-child(even)
        [data-testid="stMetricValue"] {color:#007662}
    [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;letter-spacing:-.025em}
    [data-testid="stSidebar"] a[href="#main-content"]:not(:focus) {
        position:absolute; clip-path:inset(50%); width:1px; height:1px; overflow:hidden;
    }
    .riq-brand {display:flex; gap:12px; align-items:center; font-size:1.85rem;
        font-weight:800; letter-spacing:-.04em}
    .riq-mark {
        display:inline-flex; align-items:flex-end; justify-content:center; gap:4px;
        flex:none; width:44px; height:44px; padding-bottom:10px; box-sizing:border-box;
        background:linear-gradient(140deg,#FF574B,#D21B41); border-radius:13px;
        box-shadow:inset 0 1px 0 #FFFFFF50, 0 4px 12px #AB13262E;
    }
    .riq-mark span {display:block; width:5px; height:11px; background:white; border-radius:3px}
    .riq-mark span:nth-child(2) {height:18px}
    .riq-mark span:nth-child(3) {height:25px}
    [data-testid="stSidebar"] {background:#201D24; color:#F8F7FA}
    [data-testid="stSidebar"] .riq-brand {color:white}
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {color:#D1CBD7}
    [data-testid="stSidebar"] button[kind] > div,
    [data-testid="stSidebar"] button[kind] [data-has-shortcut] {
        display:flex !important; justify-content:flex-start !important;
        width:100%; align-items:center; gap:.75rem; text-align:left;
    }
    [data-testid="stSidebar"] button[kind] [data-testid="stIconMaterial"] {
        display:inline-flex; width:22px; justify-content:center; font-size:20px;
    }
    [data-testid="stSidebar"] hr {margin:.65rem 0;border-color:#8297AC55}
    [data-testid="stSidebar"] [data-testid="stSidebarHeader"] {height:2.5rem}
    [data-testid="stMetricValue"] {font-size:clamp(1.15rem,2vw,1.85rem);overflow-wrap:anywhere}
    [data-testid="stMetricValue"] > div {white-space:normal}
    :is(button,a,input,textarea,select,[role="tab"],[role="combobox"]):focus-visible {
        outline:3px solid #458CF5 !important;outline-offset:2px;
    }
    [data-baseweb="tab-list"] {overflow-x:auto;padding:5px}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top:.25rem}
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
        min-height:40px; padding:6px 16px; background:transparent; color:inherit;
    }
    [data-testid="stSidebar"] button[kind] p {font-size:14px}
    [data-testid="stSidebar"] button[kind]:hover {background:#FFFFFF14}
    [data-testid="stSidebar"] button[kind="primary"] {
        background:#D62240; color:white; font-weight:600;
    }
    </style>
    """)


def brand() -> None:
    """Use regular HTML elements so the logo survives Streamlit sanitization."""
    st.html("""
    <div class="riq-brand">
      <span class="riq-mark" aria-hidden="true"><span></span><span></span><span></span></span>
      RetainIQ
    </div>""")


def navigation(user: Account, status: str) -> str:
    """Render one active page using native keyboard-accessible buttons."""
    current = st.session_state.setdefault("page", "Dashboard")
    with st.sidebar:
        st.markdown("[Skip to page content](#main-content)")
        brand()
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
