"""Role-aware navigation and responsive layout."""

from html import escape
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


def page_header(page: str) -> None:
    """Reuse the navigation icon and keep the keyboard skip target on the title."""
    icon, _, purpose = PAGES[page]
    with st.container(key="page_heading", horizontal=True, vertical_alignment="center"):
        st.markdown(f":material/{icon}:", width="content")
        with st.container(gap="small", key="page_intro"):
            st.title(page, anchor="main-content")
            st.caption(purpose)


def appearance() -> None:
    """Keep native theme handling for charts, dialogs, controls and grids."""
    st.html(Path(__file__).with_name("theme.html"), unsafe_allow_javascript=True)
    st.html(Path(__file__).with_name("visuals.css"))
    st.html("""
    <style>
    .stMainBlockContainer {padding:3.8rem clamp(1.5rem,3vw,3rem) 4rem;max-width:1350px}
    [data-testid="stMain"] h1 {
        font-size:clamp(1.7rem,2.5vw,2.15rem); letter-spacing:-.035em;
        padding:.45rem 0 .15rem; line-height:1.15;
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
        display:block; flex:none; width:44px; height:44px; border-radius:13px;
        background:var(--riq-logo) url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2048%2048%22%3E%3Cpath%20d%3D%22M10%2032L20%2021L26%2026L38%2013M28%2013H38V23%22%20stroke%3D%22white%22%20stroke-width%3D%224%22%20fill%3D%22none%22%20stroke-linejoin%3D%22round%22%20stroke-linecap%3D%22round%22%2F%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2233%22%20r%3D%224.5%22%20fill%3D%22%237BFFE3%22%2F%3E%3C%2Fsvg%3E") center/cover no-repeat;
    }
    [data-testid="stSidebar"] {color:var(--riq-text)}
    .riq-account {
        display:flex; align-items:center; gap:12px; padding:12px;
        background:var(--riq-panel); border:1px solid var(--riq-line);
        border-radius:14px; color:var(--riq-text);
    }
    .riq-avatar {
        display:grid; place-items:center; flex:0 0 44px; height:44px; border-radius:50%;
        background:var(--riq-active); color:var(--riq-accent);
    }
    .riq-avatar::before {
        content:""; width:28px; height:28px; background:currentColor;
        mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2028%2028%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%228%22%20r%3D%224%22%2F%3E%3Cpath%20d%3D%22M3%2023v-2a7%207%200%200%201%207-7h4%20M20%2013l6%202v4c0%203-3%206-6%207-3-1-6-4-6-7v-4z%20M17.5%2019l1.8%201.8%203.5-3.5%22%2F%3E%3C%2Fsvg%3E") center/contain no-repeat;
    }
    .riq-account strong {font-size:1rem; overflow-wrap:anywhere}
    .riq-account small {display:block; color:var(--riq-accent); font-weight:600}
    [data-testid="stSidebar"] .st-key-logout button[kind] {
        margin-top:4px; box-shadow:inset 0 0 0 1px var(--riq-line); border-radius:10px;
    }
    [data-testid="stApp"] [data-testid="stCaptionContainer"],
    [data-testid="stApp"] [data-testid="stCaptionContainer"] p {
        color:var(--riq-muted) !important; opacity:1;
    }
    [data-testid="stSidebar"] button[kind] > div,
    [data-testid="stSidebar"] button[kind] [data-has-shortcut] {
        display:flex !important; justify-content:flex-start !important;
        width:100%; align-items:center; gap:.75rem; text-align:left;
    }
    [data-testid="stSidebar"] button[kind] [data-testid="stIconMaterial"] {
        display:inline-flex; width:22px; justify-content:center; font-size:20px;
    }
    [data-testid="stSidebar"] hr {margin:.65rem 0;border-color:#8297AC55}
    [data-testid="stSidebar"] [data-testid="stSidebarHeader"] {height:2.25rem}
    @media(min-width:761px) and (max-height:800px) {
        [data-testid="stSidebar"] .stVerticalBlock {row-gap:2px !important}
        [data-testid="stSidebar"] button[kind] {min-height:37px !important}
        [data-testid="stSidebar"] hr {margin:.4rem 0}
    }
    [data-testid="stMetricValue"] {font-size:clamp(1.15rem,2vw,1.85rem);overflow-wrap:anywhere}
    [data-testid="stMetricValue"] > div {white-space:normal}
    /* Streamlit highlights the whole field. An inner outline is clipped beside icons. */
    :is(button,a,select,[role="tab"]):focus-visible {
        outline:2px solid var(--riq-accent) !important;outline-offset:2px;
    }
    [data-baseweb="tab-list"] {overflow-x:auto;padding:5px}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top:.25rem}
    @media (max-width:760px) {
        .stMainBlockContainer {padding:3.8rem 1rem 2rem}
        [data-testid="stSidebar"] button[kind] {min-height:44px !important}
        [data-testid="stMain"] [data-testid="stColumn"] {min-width:100% !important}
        [data-testid="stMain"] button:not([data-testid="stTooltipIcon"]) {min-height:44px}
        h1 {overflow-wrap:anywhere}
    }
    [data-testid="stSidebar"] .stVerticalBlock {gap:4px}
    [data-testid="stSidebar"] button[kind] {
        justify-content:flex-start; border:0; border-radius:8px;
        min-height:40px; padding:6px 16px; background:transparent; color:inherit;
    }
    [data-testid="stSidebar"] button[kind] p {font-size:14px}
    [data-testid="stSidebar"] button[kind]:hover {background:var(--riq-hover)}
    [data-testid="stSidebar"] button[kind="primary"] {
        background:var(--riq-active); color:var(--riq-accent); font-weight:600;
    }
    </style>
    """)


def brand() -> None:
    """Display the original trend arrow without embedding inline SVG markup."""
    st.html("""
    <div class="riq-brand">
      <span class="riq-mark" aria-hidden="true"></span>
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
        st.html(f"""
        <div class="riq-account">
          <span class="riq-avatar" aria-hidden="true"></span>
          <div><strong>{escape(user.username)}</strong><small>{escape(user.role)}</small></div>
        </div>""")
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
