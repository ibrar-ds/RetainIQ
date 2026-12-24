"""Streamlit sales entry and historical upload."""

from base64 import b64encode
from datetime import date
from html import escape
from uuid import uuid4
from hashlib import sha256

import streamlit as st
from app.components.suggestions import editable

from app.services import history_csv, inventory, sales
from app.components.shell import select_page


def money(pence):
    return f"£{pence / 100:,.2f}"


def _customer(engine, token):
    with st.container(border=True, key="sale_customer"):
        st.markdown(":material/person: **1 · Customer details**")
        mode = st.radio("Customer", ["Existing customer", "New customer"], horizontal=True, label_visibility="collapsed")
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


def _receipt(receipt):
    st.success(f"Bill saved · {receipt['number']}")
    with st.container(border=True, key="sale_receipt"):
        st.markdown(":material/receipt_long: **Receipt**")
        st.text(f"Customer {receipt['customer']} · {receipt['method'] if receipt['paid'] else 'Unpaid'}")
        for line in receipt["lines"]:
            _line(line)
        with st.container(key="receipt_totals"):
            for col, label in zip(st.columns(3), ("total", "paid", "balance")):
                col.metric(label.title(), money(receipt[label]), border=True)
        if st.button("New bill", icon=":material/add:", type="primary"):
            del st.session_state.receipt
            st.rerun()


def _line(line, photo=None, stock=None):
    sku, name, qty, price = line
    thumb = ""
    if stock is not None:
        image = (f'<img alt="" src="data:image/jpeg;base64,{b64encode(photo).decode()}">'
                 if photo else escape(name[:2].upper()))
        thumb = f'<span class="riq-thumb">{image}</span>'
    detail = f"{qty:,} × {money(price)}"
    if stock is not None:
        detail += f" · {stock:,} available"
    st.html(f"""
        <div class="riq-sale-line">
          {thumb}
          <div><strong>{escape(name)}</strong>
               <small>{escape(sku)} · {detail}</small></div>
          <b>{money(qty * price)}</b>
        </div>""")


def _cart(engine, token, key, options):
    cart, lines = [], []
    with st.container(border=True, key="sale_cart"):
        st.markdown(":material/shopping_cart: **2 · Bill items**")
        selected = st.multiselect("Select products", list(options),
                                  placeholder="Search by item code or name",
                                  format_func=lambda x: f"{x} · {options[x]['name']}")
        if not selected:
            st.caption("Select a product to set the quantity and see the line total.")
        ids = [options[sku]["id"] for sku in selected if options[sku]["has_photo"]]
        photos = inventory.photos(engine, token, ids) if ids else {}
        today = date.today()
        for sku in selected:
            row = options[sku]
            a, b = st.columns([3, 1], vertical_alignment="center")
            qty = b.number_input("Units", 1, row["stock"], 1, key=f"qty_{key}_{row['id']}")
            line = (sku, row["name"] or sku, qty, row["selling_pence"])
            with a:
                _line(line, photos.get(row["id"]), row["stock"])
            alert = inventory.expiry_status(row, today)
            if alert:
                st.warning(f"{alert} · {row['expiry']}. Check the product before selling.")
            lines.append(line)
            cart.append((row["id"], qty, row["selling_pence"]))
    return cart, lines


def _payment(engine, token, key, code, details, cart, lines):
    total = sum(qty * price for _, qty, price in cart)
    units = sum(qty for _, qty, _ in cart)
    st.markdown(":material/payments: **3 · Payment**")
    st.html(f'<div class="riq-bill-total"><small>Total · {units:,} unit{"s" if units != 1 else ""}</small>'
            f'<strong>{money(total)}</strong></div>')
    method = st.selectbox("Method", sales.METHODS)
    paid_key = f"paid_{key}"
    st.session_state.setdefault(paid_key, "0.00")
    paid = st.text_input("Amount paid (£)", key=paid_key)
    st.button("Pay in full", icon=":material/done_all:", width="stretch",
              disabled=not total or total > 1_000_000_000,
              on_click=st.session_state.update, args=({paid_key: f"{total / 100:.2f}"},))
    try:
        payment = inventory._pence(paid, 0)
    except ValueError as exc:
        st.error(str(exc))
        payment = None
    if payment is not None:
        if payment > total:
            st.warning(f"Payment exceeds the total by {money(payment - total)}.")
        else:
            st.html(f'<div class="riq-balance">Balance due <strong>{money(total - payment)}</strong></div>')
    incomplete = not code.strip() or (details is not None and
                                     any(not details[k].strip() for k in ("name", "phone", "location")))
    if incomplete:
        st.caption("Select a customer or complete the required customer fields.")
    elif not cart:
        st.caption("Add at least one product to save this bill.")
    # A changed cart or payment invalidates a pending Save click.
    version = sales.fingerprint([code, details, cart, method, paid])
    if st.button("Save bill", key=f"save_{key}_{version}", type="primary", width="stretch",
                 icon=":material/receipt_long:",
                 disabled=incomplete or not cart or payment is None or payment > total):
        receipt = sales.checkout(engine, token, key, code, cart, paid, method, details)
        st.session_state.receipt = dict(receipt, lines=lines, customer=code.strip().upper(), method=method)
        del st.session_state.sale_request
        st.rerun()


def _bill(engine, token):
    if st.session_state.get("receipt"):
        _receipt(st.session_state.receipt)
        return
    options = {p["code"]: p for p in sales.products(engine, token)}
    if not options:
        with st.container(key="sale_empty", border=True):
            st.markdown(":material/inventory_2: **Stock needed for checkout**")
            st.info("No active items in stock. Add a product or record a delivery to start a bill.")
            st.button("Open inventory", icon=":material/arrow_forward:", type="primary",
                      on_click=select_page, args=("Inventory",))
        return
    key = st.session_state.setdefault("sale_request", uuid4().hex)
    left, right = st.columns([1.75, 1])
    with left:
        code, details = _customer(engine, token)
        cart, lines = _cart(engine, token, key, options)
    with right.container(border=True, key="sale_payment"):
        _payment(engine, token, key, code, details, cart, lines)


def _upload(engine, token):
    st.markdown(":material/upload_file: **Import historical sales**")
    st.caption("This adds sales history without changing shop stock or live balances.")
    st.download_button("Download CSV template", history_csv.TEMPLATE, "sales.csv", "text/csv",
                       icon=":material/download:")
    st.caption("Use YYYY-MM-DD and GBP. Repeat the same invoice payment on each item line.")
    file = st.file_uploader("Historical sales · UTF-8, up to 5 MB", type="csv", max_upload_size=5)
    if file is None:
        return
    data = file.getvalue()
    result = history_csv.process(engine, token, data)
    if result["errors"]:
        st.error(f"Import stopped · {len(result['errors'])} errors")
        for error in result["errors"][:25]:
            st.text(error)
        return
    with st.container(key="receipt_totals"):
        for col, (label, field) in zip(st.columns(3), [("Item lines", "lines"), ("Invoices", "invoices"),
                                                       ("New invoices", "new")]):
            col.metric(label, result[field], border=True)
    if result.get("preview"):
        st.caption("Preview · First 10 invoices")
        st.dataframe(result["preview"], hide_index=True, width="stretch", height="auto")
    if not result["new"]:
        st.info("All invoices are already imported.")
    elif st.button("Confirm import", type="primary", key=f"import_{sha256(data).hexdigest()}"):
        saved = history_csv.process(engine, token, data, commit=True)
        if saved["errors"]:
            st.error(saved["errors"][0])
        else:
            st.success(f"Imported {saved['new']} historical invoices.")


def render(engine, token):
    with st.container(key="sale_modes"):
        mode = st.radio("Sales entry mode", ["Checkout", "Historical CSV"], horizontal=True,
                        label_visibility="collapsed")
    try:
        if mode == "Checkout":
            _bill(engine, token)
        else:
            with st.container(border=True, key="sale_upload"):
                _upload(engine, token)
    except (PermissionError, ValueError) as error:
        st.error(str(error))
