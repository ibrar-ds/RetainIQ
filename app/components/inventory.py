"""Live catalogue, product forms and stock history for the Inventory page."""

from datetime import date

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
    st.markdown("**Basic information**")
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
        st.markdown("**Price and stock**")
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
        st.markdown("**Supplier and extra details**")
        a, b = st.columns(2)
        fields["supplier"] = field(a, "Supplier / contact", "supplier")
        expiry = b.date_input("Expiry date", date.fromisoformat(row["expiry"]) if row.get("expiry") else None)
        fields["expiry"] = expiry.isoformat() if expiry else ""
        fields["notes"] = st.text_area("Notes (optional)", row.get("notes") or "", max_chars=1000)
        st.caption("Only fields marked with an asterisk (*) are required. Staff can see notes and supplier details.")
        if st.form_submit_button("Save changes" if item else "Save item", type="primary"):
            inv.save(engine, token, fields, product_id)
            _done(f"Saved {code.strip().upper()}.")


def _manage(engine, token, admin, row, catalogue):
    pid = row["id"]
    if row["active"]:
        with st.expander("Edit item"):
            _form(engine, token, admin, catalogue, row)
        with st.expander("Adjust stock"):
            rev = st.session_state.get("inventory_revision", 0)
            with st.form(f"adjust_{pid}_{rev}"):
                st.caption(f"Current stock · {row['stock']} {row['unit']}. Use a negative change for removal.")
                delta = st.number_input("Quantity change", -inv.MAX_UNITS, inv.MAX_UNITS, 0)
                reason = editable(st, "Reason", "adjust")
                if st.form_submit_button("Apply adjustment"):
                    balance = inv.adjust(engine, token, pid, delta, reason)
                    _done(f"Stock updated. New balance · {balance}")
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


def render(engine: Engine, token: str, admin: bool) -> None:
    """Use only authorized live rows. Never populate stock from demo estimates."""
    message = st.empty()
    notice = st.session_state.pop("inventory_notice", None)
    if notice:
        message.success(notice)
    try:
        catalogue = rows = inv.catalogue(engine, token)
        a, b, c = st.columns(3)
        a.metric("Active items", sum(r["active"] for r in rows), border=True)
        b.metric("Low stock", sum(r["status"] == "Low" for r in rows), border=True)
        c.metric("Critical · out of stock", sum(r["status"] == "Critical" for r in rows), border=True)
        with st.expander("＋ Add item", expanded=not rows, key="inventory_add_item"):
            _form(engine, token, admin, catalogue)
        if not rows:
            st.info("No live products yet. Add an item using your actual opening count.")
            return
        a, b, c = st.columns([2, 1, 1])
        query = editable(a, "Search", "search", saved=(r["name"] for r in catalogue),
                         placeholder="Code, name or barcode")
        category = b.selectbox("Category", sorted({r["category"] for r in rows}),
                               index=None, placeholder="All categories")
        status = c.selectbox("Status", inv.STATUSES, index=None, placeholder="All statuses")
        if query or category or status:
            rows = inv.catalogue(engine, token, query, category or "", status or "")
        if not rows:
            st.info("No results. Clear the search or filters.")
            return
        table = []
        for row in rows:
            display = {"Code": row["code"], "Item": row["name"], "Category": row["category"],
                       "Price (£)": _price(row["selling_pence"]), "Stock": row["stock"],
                       "Reorder at": row["reorder_level"], "Status": row["status"]}
            if "cost_pence" in row:
                display["Cost (£)"] = _price(row["cost_pence"]) or "—"
            table.append(display)
        st.dataframe(table, hide_index=True, width="stretch")
        st.caption("Critical at zero · Low at or below the reorder level while stock remains.")
        options = {r["code"]: r for r in rows}
        selected = st.selectbox("Manage item", list(options),
                                format_func=lambda key: f"{key} · {options[key]['name']}")
        if selected:
            _manage(engine, token, admin, options[selected], catalogue)
    except ValueError as error:
        st.error(str(error))
    except PermissionError:
        st.error("Access denied. Sign in again.")
