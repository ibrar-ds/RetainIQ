"""Live catalogue, product forms and stock history for the Inventory page."""

from datetime import date

import streamlit as st
from sqlalchemy.engine import Engine

from app.services import inventory as inv
from app.services.admin import preferences


def _done(message: str) -> None:
    st.session_state.inventory_notice = message
    st.session_state.inventory_revision = st.session_state.get("inventory_revision", 0) + 1
    st.rerun()


def _price(pence):
    return "" if pence is None else f"{pence / 100:.2f}"


def _form(engine, token, admin, item=None):
    """Use a separate form per product so edits cannot carry over between items."""
    row = item or {}
    defaults = preferences(engine, token)
    product_id = row.get("id")
    revision = st.session_state.get("inventory_revision", 0)
    with st.form(f"product_{product_id}_{revision}"):
        st.markdown("**Basic information**")
        a, b, c = st.columns(3)
        fields = {}
        code = a.text_input("Item code *", row.get("code", ""), max_chars=48, disabled=bool(item))
        fields["name"] = b.text_input("Item name *", row.get("name", ""), max_chars=100)
        fields["category"] = c.text_input("Category *", row.get("category", ""), max_chars=100)
        fields["brand"] = a.text_input("Brand", row.get("brand") or "")
        fields["barcode"] = b.text_input("Barcode", row.get("barcode") or "")
        fields["unit"] = c.text_input("Unit *", row.get("unit") or "piece")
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
                                             row.get("lead_days", defaults["lead_days"]))
        fields["shelf"] = c.text_input("Shelf / location", row.get("shelf") or "")
        st.markdown("**Supplier and extra details**")
        a, b = st.columns(2)
        fields["supplier"] = a.text_input("Supplier / contact", row.get("supplier") or "")
        expiry = b.date_input("Expiry date", date.fromisoformat(row["expiry"]) if row.get("expiry") else None)
        fields["expiry"] = expiry.isoformat() if expiry else ""
        fields["notes"] = st.text_area("Notes", row.get("notes") or "", max_chars=1000)
        st.caption("* Required · Notes and supplier details are visible to Staff.")
        if st.form_submit_button("Save changes" if item else "Save item", type="primary"):
            inv.save(engine, token, fields, product_id)
            _done(f"Saved {code.strip().upper()}.")


def _manage(engine, token, admin, row):
    pid = row["id"]
    if row["active"]:
        with st.expander("Edit item"):
            _form(engine, token, admin, row)
        with st.expander("Adjust stock"):
            rev = st.session_state.get("inventory_revision", 0)
            with st.form(f"adjust_{pid}_{rev}"):
                st.caption(f"Current stock · {row['stock']} {row['unit']}. Use a negative change for removal.")
                delta = st.number_input("Quantity change", -inv.MAX_UNITS, inv.MAX_UNITS, 0)
                reason = st.text_input("Reason", max_chars=250)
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
    notice = st.session_state.pop("inventory_notice", None)
    if notice:
        st.success(notice)
    try:
        rows = inv.catalogue(engine, token)
        a, b, c = st.columns(3)
        a.metric("Active items", sum(r["active"] for r in rows), border=True)
        b.metric("Low stock", sum(r["status"] == "Low" for r in rows), border=True)
        c.metric("Critical · out of stock", sum(r["status"] == "Critical" for r in rows), border=True)
        with st.expander("＋ Add item", expanded=not rows):
            _form(engine, token, admin)
        if not rows:
            st.info("No live products yet. Add an item using your actual opening count.")
            return
        a, b, c = st.columns([2, 1, 1])
        query = a.text_input("Search", placeholder="Code, name or barcode", max_chars=120)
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
            _manage(engine, token, admin, options[selected])
    except ValueError as error:
        st.error(str(error))
    except PermissionError:
        st.error("Access denied. Sign in again.")
