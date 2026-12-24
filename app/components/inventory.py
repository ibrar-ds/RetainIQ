"""Live catalogue, product forms and stock history for the Inventory page."""

from base64 import b64encode
from datetime import date
from html import escape

import streamlit as st
from sqlalchemy.engine import Engine

from app.services import inventory as inv
from app.services.admin import preferences
from app.components.suggestions import editable


def _done(message: str) -> None:
    st.session_state.inventory_notice = message
    st.session_state.inventory_revision = st.session_state.get("inventory_revision", 0) + 1
    st.rerun()


def _price(pence):
    return "" if pence is None else f"{pence / 100:.2f}"


def _identity(catalogue, item, prefix):
    """Resolve exact matches before the form. Enter never writes a product."""
    state = st.session_state
    code_key, name_key = prefix + "_code", prefix + "_name"
    by_code = {r["code"].casefold(): r for r in catalogue}

    def lookup_code():
        return by_code.get(state.get(code_key, "").strip().casefold())

    def lookup_name():
        name = (state.get(name_key) or "").strip().casefold()
        return [r for r in catalogue if r["active"] and r["name"].casefold() == name]

    def code_changed():
        match = lookup_code()
        if match:
            state[name_key] = match["name"]
        elif not state[code_key].strip():
            state[name_key] = None

    def name_changed():
        # An explicitly new code allows a different variant of the same product.
        if state.get(code_key, "").strip() and not lookup_code():
            return
        matches = lookup_name()
        state[code_key] = matches[0]["code"] if len(matches) == 1 else ""

    a, b, c = st.columns(3)
    code = a.text_input("Item code *", item["code"] if item else "", max_chars=48,
                        disabled=bool(item), key=code_key, on_change=None if item else code_changed)
    name = editable(b, "Item name *", "name", current=item["name"] if item else "",
                    saved=(r["name"] for r in catalogue if r["active"]),
                    key=name_key, on_change=None if item else name_changed)
    match = item or lookup_code()
    if not code.strip() and len(matches := lookup_name()) > 1:
        options = {r["code"]: r for r in matches}
        choice_key = prefix + "_variant"

        def select_variant():
            state[code_key] = state[choice_key] or ""

        c.selectbox("Choose matching item code", list(options), index=None,
                    key=choice_key, on_change=select_variant,
                    format_func=lambda k: f"{k} · {options[k]['brand'] or options[k]['unit']}")
        st.info("Several items share this name. Select a code or enter a new code for a variant.")
        return None
    if match and not match["active"]:
        st.warning("This code belongs to an inactive item. Enter a different code.")
        return None
    if match and not item:
        st.info(f"Editing existing item {match['code']}. Save changes updates details only. "
                "Use Adjust stock to record deliveries.")
    default = (match["category"] if match and name == match["name"]
               else inv.suggested_category(name, catalogue))
    category = editable(c, "Category *", "category", current=default,
                        saved=(r["category"] for r in catalogue if r["active"]),
                        key=f"{prefix}_category_{match['id'] if match else 0}_{name}")
    return match, code, name, category


def _form(engine, token, admin, catalogue, item=None):
    """Use a separate form per product so edits cannot carry over between items."""
    revision = st.session_state.get("inventory_revision", 0)
    prefix = f"product_{item['id'] if item else 'lookup'}_{revision}"
    st.markdown(":material/inventory_2: **Basic information**")
    if not item:
        st.caption("Enter an existing code or name to load an item. You can change the suggested category.")
    identity = _identity(catalogue, item, prefix)
    if not identity:
        return
    item, code, name, category = identity
    row = item or {}

    def field(column, label, key, default=""):
        return editable(column, label, key, current=row.get(key) or default,
                        saved=(r.get(key) for r in catalogue if r["active"]))

    defaults = preferences(engine, token)
    product_id = row.get("id")
    with st.form(f"{prefix}_details_{product_id}", enter_to_submit=False):
        a, b, c = st.columns(3)
        fields = dict(name=name, category=category)
        fields["brand"] = field(a, "Brand", "brand")
        fields["barcode"] = b.text_input("Barcode (optional)", row.get("barcode") or "", max_chars=100)
        fields["unit"] = field(c, "Unit *", "unit", "piece")
        st.divider()
        st.markdown(":material/sell: **Price and stock**")
        a, b, c = st.columns(3)
        fields["selling"] = a.text_input("Selling price (£) *", _price(row.get("selling_pence")))
        if admin:
            fields["cost"] = b.text_input("Cost price (£) · Admin only",
                                           _price(row.get("cost_pence"))).strip() or None
        if not item:
            fields["code"] = code
            fields["opening"] = c.number_input("Opening stock *", 0, inv.MAX_UNITS, 0)
        else:
            c.metric("Current stock", row["stock"])
        fields["reorder_level"] = a.number_input("Reorder level *", 0, inv.MAX_UNITS,
                                                 row.get("reorder_level", defaults["low_stock"]))
        fields["lead_days"] = b.number_input("Lead time (days) *", 0, inv.MAX_UNITS,
                                             row.get("lead_days", defaults["lead_days"]),
                                             help="Days from ordering to receiving stock. Use 0 for same-day delivery.")
        fields["shelf"] = field(c, "Shelf / location", "shelf")
        st.divider()
        st.markdown(":material/local_shipping: **Supplier and storage**")
        a, b = st.columns(2)
        fields["supplier"] = field(a, "Supplier / contact", "supplier")
        expiry = b.date_input("Expiry date", date.fromisoformat(row["expiry"]) if row.get("expiry") else None)
        fields["expiry"] = expiry.isoformat() if expiry else ""
        a, b = st.columns(2)
        fields["notes"] = a.text_area("Notes (optional)", row.get("notes") or "", max_chars=1000)
        upload = b.file_uploader("Product photo (optional)", type=["jpg", "jpeg", "png", "webp"],
                                 max_upload_size=5, help="One still image up to 16 megapixels.")
        remove = bool(row.get("has_photo")) and b.checkbox("Remove saved photo")
        st.caption("Only fields marked with an asterisk (*) are required. Staff can see notes and supplier details.")
        if st.form_submit_button("Save changes" if item else "Save item", type="primary"):
            inv.save(engine, token, fields, product_id, photo=upload.getvalue() if upload else None,
                     remove_photo=remove)
            _done(f"Saved {code.strip().upper()}.")


@st.dialog("Adjust stock", icon=":material/swap_vert:")
def _adjust(engine, token, row):
    st.text(f"{row['code']} · {row['name']}")
    st.caption("Enter a positive quantity for deliveries or a negative quantity for removals.")
    delta = st.number_input("Quantity change", -inv.MAX_UNITS, inv.MAX_UNITS, 0)
    reason = editable(st, "Reason", "adjust", placeholder="Choose or enter a reason")
    proposed = row["stock"] + delta
    before, after = st.columns(2)
    before.metric("Current stock", f"{row['stock']:,} {row['unit']}", border=True)
    after.metric("After adjustment", f"{proposed:,} {row['unit']}", border=True)
    if proposed < 0:
        st.error(f"Only {row['stock']:,} available. Reduce the quantity to remove.")
    elif proposed > inv.MAX_UNITS:
        st.error(f"Stock cannot exceed {inv.MAX_UNITS:,}.")
    elif not delta:
        st.caption("Enter a non-zero quantity and a reason to apply the adjustment.")
    elif not reason.strip():
        st.caption("Choose or enter a reason to continue.")
    cancel, apply = st.columns(2)
    if cancel.button("Cancel", width="stretch"):
        st.rerun()
    ready = 0 <= proposed <= inv.MAX_UNITS and delta != 0 and bool(reason.strip())
    if apply.button("Apply adjustment", type="primary", width="stretch", disabled=not ready):
        try:
            balance = inv.adjust(engine, token, row["id"], delta, reason, expected_stock=row["stock"])
        except (ValueError, PermissionError) as exc:
            st.error(str(exc))
        else:
            _done(f"Stock updated. New balance · {balance}")


def _manage(engine, token, admin, row, catalogue):
    pid = row["id"]
    if row["active"]:
        with st.expander("Edit item"):
            _form(engine, token, admin, catalogue, row)
        with st.expander("Deactivate item"):
            with st.form(f"deactivate_{pid}"):
                confirm = st.checkbox(f"Remove {row['code']} from active stock and preserve its history")
                if st.form_submit_button("Deactivate"):
                    if not confirm:
                        st.warning("Confirm deactivation first.")
                    else:
                        inv.deactivate(engine, token, pid)
                        _done("Item deactivated.")
    st.markdown("**Stock movements**")
    movements = inv.ledger(engine, token, pid)
    if movements:
        st.dataframe(movements, hide_index=True, width="stretch")
    else:
        st.caption("No movements recorded.")


def _card(row, photo, today):
    """Only embed service-generated thumbnails and escaped catalogue text."""
    name = escape(row["name"] or row["code"])
    if photo:
        image = f'<img alt="" src="data:image/jpeg;base64,{b64encode(photo).decode()}">'
    else:
        image = escape((row["name"] or row["code"])[:2].upper())
    status, tone = {"Normal": ("In stock", "ok"), "Low": ("Low stock", "warn"),
                    "Critical": ("Out of stock", "warn"), "Inactive": ("Inactive", "off")}[row["status"]]
    expiry = inv.expiry_status(row, today)
    extra = f'<span class="warn">{expiry} · {escape(row["expiry"])}</span>' if expiry else ""
    shelf = f" · {escape(row['shelf'])}" if row.get("shelf") else ""
    st.html(f"""
        <div class="riq-product">
          <div class="riq-thumb">{image}</div>
          <div class="riq-info">
            <small>{escape(row["code"])} · {escape(row["category"] or "Uncategorised")}</small>
            <strong>{name}</strong>
            <div>£{_price(row["selling_pence"])} · {row["stock"]:,} {escape(row["unit"] or "")}</div>
            <small>Reorder at {row["reorder_level"]:,}{shelf}</small>
            <div class="riq-tags"><span class="{tone}">{status}</span>{extra}</div>
          </div>
        </div>""")


def _cards(engine, token, rows, today):
    count = (len(rows) + 8) // 9
    if st.session_state.get("stock_page", 1) > count:
        st.session_state.stock_page = 1
    page = st.selectbox("Page", range(1, count+1), key="stock_page") if count > 1 else 1
    visible = rows[(page-1)*9:page*9]
    images = inv.photos(engine, token, [r["id"] for r in visible if r["has_photo"]])
    for i, row in enumerate(visible):
        if i % 3 == 0:
            columns = st.columns(3)
        with columns[i % 3]:
            _card(row, images.get(row["id"]), today)
            st.button("Manage", key=f"manage_{row['id']}", width="stretch",
                      on_click=st.session_state.update, args=({"inventory_selected": row["code"]},))


def _table(rows, today):
    table = []
    for row in rows:
        display = {"Code": row["code"], "Item": row["name"], "Category": row["category"],
                   "Price (£)": _price(row["selling_pence"]), "Stock": row["stock"],
                   "Unit": row["unit"], "Reorder at": row["reorder_level"], "Status": row["status"],
                   "Expiry": row["expiry"] or "—", "Expiry alert": inv.expiry_status(row, today)}
        if "cost_pence" in row:
            display["Cost (£)"] = _price(row["cost_pence"]) or "—"
        table.append(display)
    st.dataframe(table, hide_index=True, width="stretch", height=min(390, 38+35*len(rows)))


def _focus_stock(status=None, expiry=None):
    """A summary shortcut always opens the whole group, regardless of previous filters."""
    st.session_state.update(stock_query=None, stock_category=None, stock_status=status,
                            stock_expiry=expiry, stock_page=1)


def _summary(rows, today):
    cards = [
        ("Active items", "inventory_2", sum(r["active"] for r in rows), "Active", None),
        ("Low stock", "trending_down", sum(r["status"] == "Low" for r in rows), "Low", None),
        ("Out of stock", "remove_shopping_cart", sum(r["status"] == "Critical" for r in rows),
         "Critical", None),
        ("Expiry alerts", "event_busy", sum(bool(inv.expiry_status(r, today)) for r in rows),
         None, "All alerts"),
    ]
    with st.container(key="stock_shortcuts"):
        for col, (label, icon, count, status, expiry) in zip(st.columns(4), cards):
            selected = (not st.session_state.get("stock_query") and not st.session_state.get("stock_category")
                        and st.session_state.get("stock_status") == status
                        and st.session_state.get("stock_expiry") == expiry)
            col.button(f"{label} **{count:,}**", icon=f":material/{icon}:", width="stretch",
                       key=f"stock_show_{status or 'expiry'}", disabled=not rows,
                       type="primary" if selected else "secondary",
                       on_click=_focus_stock, args=(status, expiry))


def render(engine: Engine, token: str, admin: bool) -> None:
    """Use only authorized live rows. Never populate stock from demo estimates."""
    message = st.empty()
    notice = st.session_state.pop("inventory_notice", None)
    if notice:
        message.success(notice)
    try:
        catalogue = rows = inv.catalogue(engine, token)
        today = date.today()
        _summary(rows, today)
        with st.expander("Add item", icon=":material/add_circle:", expanded=not rows, key="inventory_add_item"):
            _form(engine, token, admin, catalogue)
        if not rows:
            st.info("No live products yet. Add an item using your actual opening count.")
            return
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown("**Product catalogue**", width="stretch")
            view = st.segmented_control("View", ["Table", "Cards"], default="Table", required=True,
                                        label_visibility="collapsed")
        filters = st.container(key="inventory_filters", border=True, gap="small")
        a, b, c, d = filters.columns([2, 1.25, 1.25, 1.2])
        query = editable(a, "Search", "search", saved=(r["name"] for r in catalogue),
                         placeholder="Find item", key="stock_query",
                         help="Search by code, name, brand or barcode.")
        category = b.selectbox("Category", sorted({r["category"] for r in rows}),
                               index=None, placeholder="All categories", key="stock_category")
        labels = {"Normal": "In stock", "Critical": "Out of stock", "Low": "Low stock"}
        status = c.selectbox("Status", ("Active", *inv.STATUSES), index=None, placeholder="All statuses",
                             key="stock_status", format_func=lambda s: labels.get(s, s))
        expiry = d.selectbox("Expiry", ["All alerts", "Expired", "Due soon"], index=None,
                             placeholder="All dates", key="stock_expiry",
                             help="Due soon covers today through the next 30 days for active items in stock.")
        tools = filters.container(horizontal=True, vertical_alignment="center")
        if query or category or status or expiry:
            tools.button("Clear filters", key="stock_clear", icon=":material/filter_alt_off:",
                         on_click=_focus_stock)
        rows = inv.filter_catalogue(catalogue, query, category or "", status or "")
        if expiry:
            rows = [r for r in rows if (alert := inv.expiry_status(r, today))
                    and expiry in ("All alerts", alert)]
            rows.sort(key=lambda r: r["expiry"])
        tools.caption(f"Showing {len(rows):,} of {len(catalogue):,} products", width="content")
        if not rows:
            st.info("No products match these filters.")
            return
        if view == "Cards":
            _cards(engine, token, rows, today)
        else:
            _table(rows, today)
        options = {r["code"]: r for r in rows}
        if st.session_state.get("inventory_selected") not in options:
            st.session_state.pop("inventory_selected", None)
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        selected = a.selectbox("Manage item", list(options), key="inventory_selected",
                               format_func=lambda key: f"{key} · {options[key]['name']}")
        if selected:
            row = options[selected]
            if b.button("Adjust stock", icon=":material/swap_vert:", type="primary",
                        disabled=not row["active"], width="stretch"):
                _adjust(engine, token, row)
            if view == "Table":
                photo = inv.photos(engine, token, [row["id"]]).get(row["id"]) if row["has_photo"] else None
                _card(row, photo, today)
            _manage(engine, token, admin, row, catalogue)
    except ValueError as error:
        st.error(str(error))
    except PermissionError:
        st.error("Access denied. Sign in again.")
