"""Streamlit sales entry and historical upload."""

from uuid import uuid4
from hashlib import sha256

import streamlit as st
from app.components.suggestions import editable

from app.services import history_csv, inventory, sales
from app.components.shell import select_page


def money(pence):
    return f"£{pence / 100:,.2f}"


def _customer(engine, token):
    with st.container(border=True):
        st.markdown("**1. Customer details**")
        mode = st.radio("Customer", ["Existing customer", "New customer"], horizontal=True)
        if mode == "Existing customer":
            query = st.text_input("Exact code, phone or name", max_chars=100)
            if query.strip():
                match = sales.find_customer(engine, token, query)
                if match:
                    st.text(f"{match['code']} · {match['name']}")
                    return match["code"], None
                st.warning("No available match. Check the code or choose New customer.")
            return "", None
        a, b = st.columns(2)
        code = a.text_input("Customer code *", max_chars=48)
        details = dict(name=b.text_input("Full name *"), phone=a.text_input("Phone *"),
                       location=editable(b, "Location *", "location"), email=a.text_input("Email (optional)"))
        return code, details


def _bill(engine, token):
    receipt = st.session_state.get("receipt")
    if receipt:
        st.success(f"Bill saved · {receipt['number']}")
        for col, label in zip(st.columns(3), ("total", "paid", "balance")):
            col.metric(label.title(), money(receipt[label]), border=True)
        if st.button("New bill", type="primary"):
            del st.session_state.receipt
            st.rerun()
        return
    options = {p["code"]: p for p in sales.products(engine, token)}
    if not options:
        st.info("No active items in stock. Add or restock a product in Inventory first.")
        st.button("Open inventory", on_click=select_page, args=("Inventory",))
        return
    key = st.session_state.setdefault("sale_request", uuid4().hex)
    code, details = _customer(engine, token)
    with st.container(border=True):
        st.markdown("**2. Bill items**")
        selected = st.multiselect("Select products", list(options),
                                  format_func=lambda x: f"{x} · {options[x]['name']}")
        cart, total = [], 0
        for sku in selected:
            row = options[sku]
            a, b, c = st.columns([2, 1, 1])
            a.text(f"{sku} · {row['name']}")
            a.caption(f"{money(row['selling_pence'])} each · {row['stock']} available")
            qty = b.number_input("Units", 1, row["stock"], 1, key=f"qty_{key}_{row['id']}")
            amount = qty * row["selling_pence"]
            c.metric("Line total", money(amount))
            total += amount
            cart.append((row["id"], qty, row["selling_pence"]))
    with st.container(border=True):
        st.markdown("**3. Payment**")
        a, b = st.columns(2)
        method = a.selectbox("Method", sales.METHODS)
        paid = b.text_input("Amount paid (£)", value="0.00")
        payment = inventory._pence(paid, 0)
        a.metric("Total", money(total))
        b.metric("Balance due", money(total - payment))
        if payment > total:
            st.warning("Amount paid exceeds this bill.")
        # Changing the displayed selection or prices invalidates a pending button click.
        version = sales.fingerprint([code, details, cart, method, paid])
        if st.button("Save bill", key=f"save_{key}_{version}", type="primary",
                     disabled=not cart or not code.strip() or payment > total):
            st.session_state.receipt = sales.checkout(
                engine, token, key, code, cart, paid, method, details
            )
            del st.session_state.sale_request
            st.rerun()


def _upload(engine, token):
    st.caption("Historical sales only · No change to shop stock or live balances.")
    st.download_button("Download CSV template", history_csv.TEMPLATE, "sales.csv", "text/csv")
    st.caption("Use YYYY-MM-DD and GBP. Repeat the same invoice payment on each item line.")
    file = st.file_uploader("Historical sales · UTF-8, up to 5 MB", type="csv")
    if file is None:
        return
    data = file.getvalue()
    result = history_csv.process(engine, token, data)
    if result["errors"]:
        st.error(f"Import stopped · {len(result['errors'])} errors")
        for error in result["errors"][:25]:
            st.text(error)
        return
    st.text(f"{result['lines']} lines · {result['invoices']} invoices · {result['new']} new")
    if result.get("preview"):
        st.dataframe(result["preview"], hide_index=True)
    if not result["new"]:
        st.info("All invoices are already imported.")
    elif st.button("Confirm import", type="primary", key=f"import_{sha256(data).hexdigest()}"):
        saved = history_csv.process(engine, token, data, commit=True)
        if saved["errors"]:
            st.error(saved["errors"][0])
        else:
            st.success(f"Imported {saved['new']} historical invoices.")


def render(engine, token):
    mode = st.radio("Sales entry mode", ["Checkout", "Historical CSV"], horizontal=True)
    try:
        if mode == "Checkout":
            _bill(engine, token)
        else:
            _upload(engine, token)
    except (PermissionError, ValueError) as error:
        st.error(str(error))
