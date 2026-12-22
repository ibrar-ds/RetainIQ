"""Admin customer and invoice workspace."""

from datetime import date
from uuid import uuid4

import streamlit as st
from app.components.suggestions import editable
from app.services.admin import preferences

from app.components.sales import money
from app.services import customers as ledger
from app.services.sales import METHODS


def _amount(value):
    return "Unknown" if value is None else money(value)


def _label(row):
    code = row["code"]
    return (row["name"] or f"Customer-{code}") if code else "Anonymous"


def _metrics(row, source):
    labels = ["Net purchases", "Paid", "Balance due" if source == "live" else "Historical balance"]
    for column, label, key in zip(st.columns(3), labels, ("total", "paid", "due")):
        column.metric(label, _amount(row[key]), border=True)


def _ranking(engine, token, source):
    a, b = st.columns([3, 1])
    period = a.radio("Top five by net purchases", ledger.PERIODS,
                     horizontal=True, key=f"period_{source}")
    today = preferences(engine, token)["app_date"] if source == "retail_ii" else date.today()
    cutoff = b.date_input("Through", today, min_value=date(1900, 1, 1),
                          max_value=date.today() if date.today() > today else today,
                          key=f"cutoff_{source}")
    if not cutoff:
        return
    rows = ledger.top(engine, token, source, period, cutoff)
    if not rows:
        st.info("No positive customer purchases for this period.")
        return
    st.dataframe([{"Customer": _label(r), "Code": r["code"], "Bills": r["invoices"],
                   "Net purchases": money(r["total"]), "Paid": _amount(r["paid"]),
                   "Balance": _amount(r["due"])} for r in rows], hide_index=True, width="stretch")


def _payment(engine, token, bill):
    number, due = bill["number"], bill["due"]
    identity = (number, due)
    if st.session_state.get("settlement_target") != identity:
        st.session_state.settlement_target = identity
        st.session_state.settlement_key = uuid4().hex
    key = st.session_state.settlement_key
    with st.form(f"payment_{key}"):
        a, b = st.columns(2)
        amount = a.text_input("Payment (£)", f"{due / 100:.2f}")
        method = b.selectbox("Payment method", METHODS)
        if st.form_submit_button("Record payment", type="primary"):
            ledger.settle(engine, token, number, amount, method, key, expected_due=due)
            st.session_state.ledger_notice = "Payment recorded."
            st.rerun()


def _show_bills(engine, token, source, rows):
    if not rows:
        st.info("No bills match this selection.")
        return
    st.dataframe([{"Bill": r["number"], "Date": r["issued_at"], "Customer": _label(r),
                   "Total": money(r["total"]), "Paid": _amount(r["paid"]),
                   "Balance": _amount(r["due"]), "Status": r["status"]} for r in rows],
                 hide_index=True, width="stretch", height="auto")
    number = st.selectbox("Bill details", [r["number"] for r in rows])
    bill = ledger.detail(engine, token, source, number)
    st.text(f"{_label(bill)} · {bill['issued_at']} · {bill['status']}")
    st.dataframe([{"Code": r["code"], "Item": r.get("description") or r["code"],
                   "Units": r["quantity"], "Unit price": f"£{r['mills']/1000:,.3f}",
                   "Line total": money(r["amount"])} for r in bill["items"]],
                 hide_index=True, width="stretch")
    if source == "live":
        st.markdown("**Payments on this bill**")
        if bill["payments"]:
            st.dataframe([{"Date (UTC)": r["paid_at"], "Method": r["method"],
                           "Amount": money(r["amount_pence"])} for r in bill["payments"]],
                         hide_index=True)
        else:
            st.caption("No payments yet.")
        if bill["due"] > 0:
            _payment(engine, token, bill)


def _directory(engine, token, source, blocked):
    query = st.text_input("Search by name, code or phone", max_chars=120)
    matches = ledger.search(engine, token, source, query, blocked=blocked)
    if not matches:
        st.info("No matching customers. Check the source and search terms. "
                    "For historical customer codes, choose Workbook.")
        return
    options = {r["code"]: r for r in matches}
    code = st.selectbox("Customer", list(options), key=f"customer_{source}_{blocked}",
                        format_func=lambda c: f"{c} · {_label(options[c])}")
    if not code:
        return
    if blocked:
        st.text(f"Blocked · {options[code]['block_reason']}")
    else:
        account = ledger.account(engine, token, source, code)
        profile = account["profile"]
        countries = sorted({b["country"] for b in account["bills"] if b["country"]})
        st.text(f"Phone: {profile['phone'] or 'Not available'} · "
                f"Email: {profile['email'] or 'Not available'} · "
                f"Location: {profile['location'] or 'Not available'}")
        if countries:
            st.caption("Invoice countries · " + ", ".join(countries))
        _metrics(account, source)
    action = "Unblock" if blocked else "Block"
    with st.expander(f"{action} customer", expanded=blocked):
        with st.form(f"{action}_{source}_{code}"):
            reason = editable(st, "Reason", action.lower())
            if st.form_submit_button(f"{action} customer"):
                ledger.set_blocked(engine, token, source, code, not blocked, reason)
                st.session_state.ledger_notice = f"Customer {action.lower()}ed."
                st.rerun()
    if not blocked:
        _show_bills(engine, token, source, account["bills"])


def render(engine, token):
    if notice := st.session_state.pop("ledger_notice", None):
        st.success(notice)
    source = st.selectbox("Source", list(ledger.SOURCES), format_func=ledger.SOURCES.get)
    if source == "retail_ii":
        st.caption("Workbook · Payments are unknown. Customer labels use original codes.")
    elif source == "csv":
        st.caption("CSV history · Imported amounts only. No live receivables.")
    view = st.radio("View", ["Top customers", "Customer ledger", "All bills", "Blocked"],
                    horizontal=True)
    try:
        if view == "Top customers":
            _ranking(engine, token, source)
        elif view == "All bills":
            a, b = st.columns([2, 1])
            query = a.text_input("Search bill number", max_chars=100)
            status = b.selectbox("Status", ["All", "Unpaid", "Partial", "Paid", "Unknown"])
            selection = (source, query, status)
            if st.session_state.get("bill_filter") != selection:
                st.session_state.bill_filter = selection
                st.session_state.bill_offset = 0
            offset = st.session_state.bill_offset
            rows = ledger.bills(engine, token, source, query, status, offset)
            a, b, c = st.columns(3)
            if a.button("Previous", disabled=offset == 0):
                st.session_state.bill_offset -= 50
                st.rerun()
            b.caption(f"Page {offset // 50 + 1}")
            if c.button("Next page", disabled=len(rows) <= 50):
                st.session_state.bill_offset += 50
                st.rerun()
            _show_bills(engine, token, source, rows[:50])
        else:
            _directory(engine, token, source, view == "Blocked")
    except (PermissionError, ValueError) as exc:
        st.error(str(exc))
