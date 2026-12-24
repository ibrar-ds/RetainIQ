"""Admin customer and invoice workspace."""

from datetime import date
from html import escape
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


def _metrics(row, source, *, bill=False):
    labels = ["Bill total" if bill else "Net purchases", "Paid",
              "Balance due" if source == "live" else "Historical balance"]
    with st.container(key="bill_totals" if bill else "ledger_totals"):
        for column, label, key, icon in zip(st.columns(3), labels, ("total", "paid", "due"),
                                            ("shopping_bag", "payments", "account_balance_wallet")):
            column.metric(label, _amount(row[key]), border=True, icon=f":material/{icon}:")


def _open_account(source: str, code: str) -> None:
    st.session_state.ledger_view = "Customer ledger"
    st.session_state[f"ledger_search_{source}_False"] = code
    st.session_state[f"customer_{source}_False"] = code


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
        st.info("No positive customer purchases for this period. Try All time or change Source.")
        return
    with st.container(border=True, key="customer_ranking"):
        st.subheader("Top customers", anchor=False)
        st.caption("Bars compare net purchases with the highest total for this period.")
        for rank, row in enumerate(rows, 1):
            share = 100 * row["total"] / rows[0]["total"]
            info, action = st.columns([5, 1], vertical_alignment="center")
            count = row["invoices"]
            payment = ("Payment history unavailable" if row["paid"] is None else
                       f'Paid {money(row["paid"])} · Balance {money(row["due"])}')
            info.html(f"""
                <div class="riq-ranking">
                  <span>{rank}</span>
                  <div>
                    <div><b>{escape(_label(row))}</b><strong>{money(row["total"])}</strong></div>
                    <div class="riq-track"><div style="width:{share}%"></div></div>
                    <small>{escape(row["code"])} · {count} {"bill" if count == 1 else "bills"}
                    · {payment}</small>
                  </div>
                </div>""")
            action.button("Ledger", key=f"open_ledger_{source}_{rank}", width="stretch",
                          on_click=_open_account, args=(source, row["code"]),
                          help=f"Open the full account for {row['code']}")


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
    st.caption(f"Bills shown · {len(rows):,}   |   Net total shown · "
               f"{money(sum(r['total'] for r in rows))}")
    st.dataframe([{"Bill": r["number"], "Date": r["issued_at"], "Customer": _label(r),
                   "Total": money(r["total"]), "Paid": _amount(r["paid"]),
                   "Balance": _amount(r["due"]), "Status": r["status"]} for r in rows],
                 hide_index=True, width="stretch", height="auto")
    with st.container(border=True, key="ledger_receipt"):
        number = st.selectbox("Bill details", [r["number"] for r in rows],
                              key=f"ledger_bill_{source}")
        _receipt(engine, token, source, number)


def _receipt(engine, token, source: str, number: str) -> None:
    bill = ledger.detail(engine, token, source, number)
    status = bill["status"] if bill["paid"] is not None else "Payment unknown"
    st.html(f"""<div class="riq-bill-heading">
        <b>{escape(_label(bill))}</b><span>{escape(bill["issued_at"])}</span>
        <strong>{status}</strong></div>""")
    _metrics(bill, source, bill=True)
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
    left, right = st.columns(2)
    query = left.text_input("Search by name, code or phone", max_chars=120, icon=":material/search:",
                            key=f"ledger_search_{source}_{blocked}")
    matches = ledger.search(engine, token, source, query, blocked=blocked)
    if not matches:
        st.info("No matching customers. Check the source and search terms. "
                    "For historical customer codes, choose Workbook.")
        return
    options = {r["code"]: r for r in matches}
    code = right.selectbox("Customer", list(options), key=f"customer_{source}_{blocked}",
                        format_func=lambda c: f"{c} · {_label(options[c])}")
    if not code:
        return
    if blocked:
        st.text(f"Blocked · {options[code]['block_reason']}")
    else:
        account = ledger.account(engine, token, source, code)
        profile = account["profile"]
        countries = sorted({b["country"] for b in account["bills"] if b["country"]})
        contacts = [profile[k] for k in ("phone", "email", "location") if profile[k]]
        if countries:
            contacts.append("Invoice countries · " + ", ".join(countries))
        st.html(f"""<div class="riq-ledger-profile">
            <span>{escape(_label(profile)[:1].upper())}</span>
            <div><b>{escape(_label(profile))}</b> · {escape(code)}
            <small>{escape(" · ".join(contacts) or "No contact details recorded")}</small></div>
            </div>""")
        st.caption("Account totals · All dates")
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
    a, b = st.container(key="ledger_filters", border=True).columns([1, 2.35])
    source = a.selectbox("Source", list(ledger.SOURCES), format_func=ledger.SOURCES.get)
    view = b.radio("View", ["Top customers", "Customer ledger", "All bills", "Blocked"],
                   horizontal=True, key="ledger_view")
    if source == "retail_ii":
        st.caption("Workbook · Payments are unknown. Customer labels use original codes.")
    elif source == "csv":
        st.caption("CSV history · Imported amounts only. No live receivables.")
    try:
        if view == "Top customers":
            _ranking(engine, token, source)
        elif view == "All bills":
            a, b = st.columns([2, 1])
            query = a.text_input("Search bill number", max_chars=100, icon=":material/search:")
            status = b.selectbox("Status", ["All", "Unpaid", "Partial", "Paid", "Unknown"])
            selection = (source, query, status)
            if st.session_state.get("bill_filter") != selection:
                st.session_state.bill_filter = selection
                st.session_state.bill_offset = 0
            offset = st.session_state.bill_offset
            rows = ledger.bills(engine, token, source, query, status, offset)
            a, b, c = st.container(key="bill_pages").columns([2, 1, 2], vertical_alignment="center")
            if a.button("Previous", icon=":material/chevron_left:", disabled=offset == 0):
                st.session_state.bill_offset -= 50
                st.rerun()
            b.caption(f"Page {offset // 50 + 1}")
            if c.button("Next page", icon=":material/chevron_right:", disabled=len(rows) <= 50):
                st.session_state.bill_offset += 50
                st.rerun()
            _show_bills(engine, token, source, rows[:50])
        else:
            _directory(engine, token, source, view == "Blocked")
    except (PermissionError, ValueError) as exc:
        st.error(str(exc))
