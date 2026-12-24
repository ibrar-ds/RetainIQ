"""Authorized live inventory operations. Historical products never enter this ledger."""

from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re

from PIL import Image, ImageOps
from sqlalchemy.engine import Engine

from app.services import auth

STATUSES = ("Normal", "Low", "Critical", "Inactive")
OPTIONAL = ("brand", "barcode", "shelf", "supplier", "notes", "expiry")
MAX_UNITS = 1_000_000_000
EXPIRY_DAYS = 30


def expiry_status(row, today):
    """Use the shop's local date, independent of the historical workbook cutoff."""
    if not row["active"] or not row["stock"] or not row["expiry"]:
        return ""
    end = date.fromisoformat(row["expiry"])
    if end < today:
        return "Expired"
    return "Due soon" if end <= today + timedelta(days=EXPIRY_DAYS) else ""


def _thumbnail(content: bytes) -> bytes:
    if not isinstance(content, bytes) or len(content) > 5 * 1024 * 1024:
        raise ValueError("Choose a JPEG, PNG or WebP photo up to 5 MB.")
    try:
        with Image.open(BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as photo:
            if photo.width * photo.height > 16_000_000 or getattr(photo, "is_animated", False):
                raise ValueError("Choose one still photo up to 16 megapixels.")
            photo.thumbnail((512, 512))
            rgba = ImageOps.exif_transpose(photo).convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            out = BytesIO()
            clean.save(out, "JPEG", quality=85)
            return out.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Unable to read photo. Choose a valid JPEG, PNG or WebP file.") from exc


def photos(engine, token, ids):
    """Fetch only the visible product thumbnails after checking Inventory access."""
    with _access(engine, token) as (conn, _):
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        rows = conn.exec_driver_sql(f"""
            SELECT p.id, i.thumbnail FROM products p JOIN product_images i ON p.id=i.product_id
            WHERE p.source='live' AND p.id IN ({placeholders})""", tuple(ids))
        return dict(rows.all())

_CATEGORIES = {
    "Eggs": "egg eggs",
    "Bakery": "bread bun buns cake cakes loaf croissant",
    "Snacks": "chips biscuit biscuits chocolate crackers",
    "Frozen food": "frozen",
    "Dairy": "milk cheese yogurt yoghurt butter cream",
    "Beverages": "tea coffee juice water cola soda",
    "Groceries": "rice flour sugar salt oil pasta lentils",
    "Fruit and vegetables": "apple apples banana bananas tomato tomatoes potato potatoes onion onions",
    "Personal care": "soap shampoo toothpaste deodorant",
    "Household": "detergent cleaner broom",
    "Stationery": "notebook pen pencil eraser marker",
    "Clothing": "shirt trousers jeans socks",
    "Electronics": "charger laptop keyboard headphones",
    "Accessories": "bag purse wallet",
}


def suggested_category(name, catalogue):
    """Prefer a consistent saved category. Leave unfamiliar products for manual selection."""
    name = name.strip().casefold()
    labels = {r["category"] for r in catalogue if r["active"] and r["name"].casefold() == name}
    if labels:
        return next(iter(labels)) if len(labels) == 1 else ""
    words = set(re.findall(r"[^\W\d_]+", name))
    return next((label for label, terms in _CATEGORIES.items() if words.intersection(terms.split())), "")


@contextmanager
def _access(engine: Engine, token: str, *, write=False, cost=False):
    """Check the session and perform the operation in one SQLite transaction."""
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        actor = auth._account(conn, token)
        if actor and "Inventory" in actor.pages and (not cost or actor.role == "Admin"):
            yield conn, actor
            return
        auth._event(conn, "access_denied", actor.id if actor else None, "Inventory")
    raise PermissionError("Inventory access denied.")


def _text(value, field, required=False, limit=100):
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError(f"Invalid {field}. Maximum length is {limit}.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"Enter {field}.")
    return value


def _integer(value, field, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_UNITS:
        raise ValueError(f"Enter a whole number from {minimum} to {MAX_UNITS} for {field}.")
    return value


def _pence(value, minimum):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Enter a valid GBP price.") from None
    if (not amount.is_finite() or not minimum <= amount <= 10_000_000
            or amount.as_tuple().exponent < -2):
        raise ValueError(f"Enter a GBP price from {minimum} to 10000000 with up to two decimals.")
    return int(amount * 100)


def _product(conn, product_id):
    row = conn.exec_driver_sql(
        "SELECT id,stock,active FROM products WHERE source='live' AND id=?",
        (_integer(product_id, "product ID", 1),),
    ).first()
    if not row:
        raise ValueError("Live product not found.")
    return row


def _reconcile(conn, product_id, stock):
    total = conn.exec_driver_sql(
        "SELECT coalesce(sum(delta),0) FROM stock_movements WHERE product_id=?", (product_id,)
    ).scalar_one()
    if total != stock:
        raise ValueError("Stock and movement history disagree. Review the ledger before continuing.")


def _movement(conn, actor, product_id, delta, reason, *, invoice_id=None):
    item = _product(conn, product_id)
    if not item.active:
        raise ValueError("This product is inactive.")
    balance = item.stock + delta
    if not 0 <= balance <= MAX_UNITS:
        raise ValueError("Adjustment would make stock negative or exceed the stock limit.")
    conn.exec_driver_sql("UPDATE products SET stock=? WHERE id=?", (balance, product_id))
    conn.exec_driver_sql("""
        INSERT INTO stock_movements(product_id,user_id,delta,reason,invoice_id) VALUES (?,?,?,?,?)
    """, (product_id, actor.id, delta, reason, invoice_id))
    _reconcile(conn, product_id, balance)
    auth._event(conn, "stock_adjusted", actor.id, f"product={product_id} delta={delta}")
    return balance


def save(engine: Engine, token: str, fields: dict, product_id: int | None = None,
         *, photo: bytes | None = None, remove_photo=False) -> int:
    """Create or replace descriptive fields. Only creation accepts opening stock."""
    if photo is not None and remove_photo:
        raise ValueError("Choose either a replacement photo or Remove photo.")
    thumbnail = _thumbnail(photo) if photo is not None else None
    with _access(engine, token, write=True, cost="cost" in fields or "cost_pence" in fields) as (conn, actor):
        allowed = {"name", "category", "unit", "selling", "cost", "reorder_level", "lead_days", *OPTIONAL}
        if product_id is None:
            allowed.update(("code", "opening"))
        if fields.keys() - allowed:
            raise ValueError("Unexpected product field. Use stock adjustments to change quantity.")
        values = {key: _text(fields.get(key), key, True) for key in ("name", "unit")}
        for key in OPTIONAL:
            values[key] = _text(fields.get(key, ""), key, limit=1000 if key == "notes" else 100) or None
        if values["expiry"]:
            values["expiry"] = date.fromisoformat(values["expiry"]).isoformat()
        values["selling_pence"] = _pence(fields.get("selling"), Decimal("0.01"))
        if "cost" in fields:
            values["cost_pence"] = None if fields["cost"] is None else _pence(fields["cost"], 0)
        for key in ("reorder_level", "lead_days"):
            values[key] = _integer(fields.get(key), key)
        category = _text(fields.get("category"), "category", True)
        conn.exec_driver_sql("INSERT INTO categories(name) VALUES (?) ON CONFLICT DO NOTHING", (category,))
        values["category_id"] = conn.exec_driver_sql(
            "SELECT id FROM categories WHERE name=?", (category,)
        ).scalar_one()
        # Column names below come exclusively from the fixed field lists above.
        if product_id is None:
            code = _text(fields.get("code"), "item code", True, 48).upper()
            if conn.exec_driver_sql(
                "SELECT 1 FROM products WHERE source='live' AND code=? COLLATE NOCASE", (code,)
            ).first():
                raise ValueError("Item code already exists, including inactive items.")
            opening = _integer(fields.get("opening"), "opening stock")
            values.update(source="live", code=code, stock=0)
            columns = ",".join(values)
            placeholders = ",".join("?" for _ in values)
            product_id = conn.exec_driver_sql(
                f"INSERT INTO products ({columns}) VALUES ({placeholders})", tuple(values.values())
            ).lastrowid
            action = "product_created"
            if opening:
                _movement(conn, actor, product_id, opening, "Opening stock")
        else:
            if not _product(conn, product_id).active:
                raise ValueError("This product is inactive.")
            assignments = ",".join(f"{key}=?" for key in values)
            conn.exec_driver_sql(f"UPDATE products SET {assignments} WHERE id=?",
                                 (*values.values(), product_id))
            action = "product_edited"
        if thumbnail is not None:
            conn.exec_driver_sql("INSERT OR REPLACE INTO product_images VALUES (?,?)", (product_id, thumbnail))
        elif remove_photo:
            conn.exec_driver_sql("DELETE FROM product_images WHERE product_id=?", (product_id,))
        auth._event(conn, action, actor.id, f"product={product_id}")
        return product_id


def adjust(engine: Engine, token: str, product_id: int, delta: int, reason: str,
           *, expected_stock: int | None = None) -> int:
    """Post a signed adjustment with a mandatory explanation."""
    with _access(engine, token, write=True) as (conn, actor):
        if not _integer(delta, "change", -MAX_UNITS):
            raise ValueError("Enter a nonzero change.")
        if expected_stock is not None and _product(conn, product_id).stock != expected_stock:
            raise ValueError("Stock changed. Close this dialog and check the latest balance.")
        return _movement(conn, actor, product_id, delta, _text(reason, "a reason", True, 250))


def deactivate(engine: Engine, token: str, product_id: int) -> None:
    """Retain the product, its balance and all past references."""
    with _access(engine, token, write=True) as (conn, actor):
        if not _product(conn, product_id).active:
            raise ValueError("Already inactive.")
        conn.exec_driver_sql("UPDATE products SET active=0 WHERE id=?", (product_id,))
        auth._event(conn, "product_deactivated", actor.id, f"product={product_id}")


def ledger(engine: Engine, token: str, product_id: int) -> list[dict]:
    with _access(engine, token) as (conn, _):
        item = _product(conn, product_id)
        _reconcile(conn, product_id, item.stock)
        rows = conn.exec_driver_sql("""
            SELECT m.recorded_at AS utc, u.username, m.reason, m.delta,
                   sum(m.delta) OVER (ORDER BY m.id) AS balance
            FROM stock_movements m LEFT JOIN users u ON u.id=m.user_id
            WHERE m.product_id=? ORDER BY m.id DESC
        """, (product_id,))
        return [dict(row) for row in rows.mappings()]


def filter_catalogue(rows: list[dict], query="", category="", status="") -> list[dict]:
    """Filter the already authorized live rows without a second catalogue read."""
    query = _text(query, "search", limit=120).casefold()
    category = _text(category, "category")
    if status and status not in (*STATUSES, "Active"):
        raise ValueError("Unknown stock status.")
    if not (query or category or status):
        return rows
    return [r for r in rows
            if (not category or r["category"] == category)
            and (not status or r["status"] == status or (status == "Active" and r["active"]))
            and (not query or any(query in (r[k] or "").casefold()
                                  for k in ("code", "name", "barcode", "brand")))]


def catalogue(engine: Engine, token: str, query="", category="", status="") -> list[dict]:
    """Search live items with literal substrings and role-specific SQL projections."""
    with _access(engine, token) as (conn, actor):
        cost = ",p.cost_pence" if actor.role == "Admin" else ""
        rows = conn.exec_driver_sql(f"""
            SELECT p.id,p.code,p.name,c.name AS category,p.brand,p.barcode,p.unit,
                   p.selling_pence,p.stock,p.reorder_level,p.lead_days,p.shelf,
                   p.supplier,p.expiry,p.notes,p.active{cost},
                   EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=p.id) AS has_photo,
                   CASE WHEN p.active=0 THEN 'Inactive' WHEN p.stock=0 THEN 'Critical'
                        WHEN p.stock<=p.reorder_level THEN 'Low' ELSE 'Normal' END AS status
            FROM products p LEFT JOIN categories c ON c.id=p.category_id
            WHERE p.source='live' ORDER BY p.code
        """)
        return filter_catalogue([dict(r) for r in rows.mappings()], query, category, status)
