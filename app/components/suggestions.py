"""Editable suggestions for repeatable fields. Only use data visible on the current page."""

DEFAULTS = {
    "name": ("Milk", "Bread", "Eggs", "Rice", "Flour", "Sugar", "Tea", "Coffee", "Water",
             "Cooking oil", "Soap", "Shampoo", "Notebook", "Pen", "Bag"),
    "category": ("Dairy", "Eggs", "Bakery", "Groceries", "Beverages", "Snacks", "Frozen food",
                 "Fruit and vegetables", "Household", "Personal care", "Stationery",
                 "Clothing", "Electronics", "Travel", "Accessories"),
    "brand": ("Unbranded", "Store brand", "Nestlé", "Olper's", "Milkpak", "Dairy Milk",
              "Pepsi", "Coca-Cola", "Dove", "Dettol", "Samsung"),
    "unit": ("piece", "pack", "box", "carton", "bottle", "can", "bag", "sheet", "pair",
             "dozen", "roll", "kg", "g", "litre", "ml", "metre"),
    "shelf": ("Shelf A1", "Shelf A2", "Shelf B1", "Shelf B2", "Front counter",
              "Display rack", "Refrigerator", "Freezer", "Stockroom", "Warehouse"),
    "supplier": ("Manufacturer", "Local wholesaler", "Distributor", "Direct import"),
    "adjust": ("Stock received", "Stock count correction", "Damaged goods", "Expired goods",
               "Return to supplier", "Customer return", "Missing stock"),
    "block": ("Account review", "Payment dispute", "Duplicate account", "Customer request"),
    "unblock": ("Review completed", "Payment resolved", "Identity verified", "Blocked in error"),
    "location": ("Islamabad", "Rawalpindi", "Peshawar", "Lahore", "Karachi", "Quetta",
                 "Faisalabad", "Multan", "Abbottabad", "Mardan", "London", "Manchester", "Birmingham"),
    "subject": ("Account access", "Inventory issue", "Sales or payment issue", "Report issue",
                "Data import", "Forecast or churn question", "Feature request", "General question"),
}


def choices(field, saved=(), current=""):
    """Prefer the item's exact spelling, then saved shop values, then starter suggestions."""
    unique = {}
    for value in (current, *saved, *DEFAULTS.get(field, ())):
        if value and value.strip():
            unique.setdefault(value.strip().casefold(), value.strip())
    return list(unique.values())


def editable(container, label, field, *, saved=(), current="", placeholder="Select or type a new value",
             key=None, on_change=None, help=None):
    options = choices(field, saved, current)
    return container.selectbox(label, options, index=0 if current else None,
                               accept_new_options=True, placeholder=placeholder,
                               key=key, on_change=on_change, help=help) or ""
