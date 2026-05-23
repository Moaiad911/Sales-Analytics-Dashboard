from datetime import datetime

from db_connection import orders_col, order_items_col
def _log(verbose, msg):
    if verbose:
        print(msg)


def _parse_date(value):
    """Accept either a datetime or a 'YYYY-MM-DD' string."""
    if isinstance(value, datetime):
        return value
    return datetime.strptime(value, "%Y-%m-%d")


def _build_order_doc(data):
    
    return {
        "order_id":           data["order_id"],
        "date":               _parse_date(data["date"]),
        "status":             data.get("status", "Pending"),
        "fulfilment":         data.get("fulfilment", "Merchant"),
        "sales_channel":      data.get("sales_channel", "Amazon.in"),
        "ship_service_level": data.get("ship_service_level", "Standard"),
        "courier_status":     data.get("courier_status", "Pending"),
        "currency":           data.get("currency", "INR"),
        "total_amount":       float(data["total_amount"]),
        "is_b2b":             bool(data.get("is_b2b", False)),

        # One-to-One embedded sub-document
        "shipping": {
            "city":        str(data.get("ship_city", "UNKNOWN")).upper(),
            "state":       str(data.get("ship_state", "UNKNOWN")).upper(),
            "postal_code": int(data.get("ship_postal_code", 0)),
            "country":     str(data.get("ship_country", "IN")).upper(),
        },

        # Embedded array
        "promotions": data.get("promotions", []),

        # Soft-delete pattern (consistent with data_loader)
        "created_at": datetime.now(),
        "deleted_at": None,
    }

def create_order(order_data, verbose=False):
    """Insert a single order. Returns the inserted _id."""
    doc = _build_order_doc(order_data)
    result = orders_col.insert_one(doc)
    _log(verbose, f"✅ Order inserted with _id: {result.inserted_id}")
    return result.inserted_id


def create_orders_bulk(orders_list, verbose=False):
    """Bulk-insert multiple orders. Returns list of inserted _ids."""
    docs = [_build_order_doc(o) for o in orders_list]
    result = orders_col.insert_many(docs, ordered=False)
    _log(verbose, f"✅ {len(result.inserted_ids)} orders inserted in bulk")
    return result.inserted_ids

def read_orders(filter_query=None, projection=None, *,
                sort_field="total_amount", sort_order=-1,
                limit=10, skip=0, include_deleted=False, verbose=False):
    """
    Flexible read with projection, sort, skip, limit.

    By default excludes soft-deleted orders (deleted_at: None).
    Pass include_deleted=True to bypass that filter.
    """
    query = dict(filter_query) if filter_query else {}
    if not include_deleted and "deleted_at" not in query:
        query["deleted_at"] = None

    cursor = (
        orders_col.find(query, projection)
        .sort(sort_field, sort_order)
        .skip(skip)
        .limit(limit)
    )
    results = list(cursor)
    _log(verbose, f"📋 Found {len(results)} orders")
    return results


def read_order_by_id(order_id, *, include_deleted=False, verbose=False):
    """Find a single order by order_id."""
    query = {"order_id": order_id}
    if not include_deleted:
        query["deleted_at"] = None

    result = orders_col.find_one(query)
    _log(verbose,
         f"📋 Found order: {order_id}" if result
         else f"❌ Order not found: {order_id}")
    return result


def read_orders_by_amount_range(min_amount, max_amount, **kwargs):
    """Orders where total_amount is between min and max ($gte / $lte)."""
    return read_orders(
        {"total_amount": {"$gte": min_amount, "$lte": max_amount}},
        **kwargs,
    )


def read_orders_by_status_list(status_list, **kwargs):
    """Orders with status in the given list ($in)."""
    return read_orders({"status": {"$in": status_list}}, **kwargs)


def read_orders_not_in_cities(city_list, **kwargs):
    """Orders NOT shipped to any of the given cities ($nin)."""
    return read_orders({"shipping.city": {"$nin": city_list}}, **kwargs)


def read_orders_not_cancelled(**kwargs):
    """Orders where status != 'Cancelled' ($ne)."""
    return read_orders({"status": {"$ne": "Cancelled"}}, **kwargs)


def read_active_orders(limit=10, **kwargs):
    """Convenience: read non-deleted orders (default behavior)."""
    return read_orders(limit=limit, **kwargs)

def update_order_status(order_id, new_status, verbose=False):
    """Update one order's status."""
    result = orders_col.update_one(
        {"order_id": order_id},
        {"$set": {"status": new_status, "updated_at": datetime.now()}},
    )
    _log(verbose,
         f"✅ matched={result.matched_count}, modified={result.modified_count}")
    return result


def update_order_fields(order_id_or_mongo_id, fields, *,
                        by_mongo_id=False, verbose=False):
    """
    Generic update for the GUI's edit dialog.

    fields: dict of dot-notation paths → new values, e.g.
            {"status": "Shipped", "shipping.city": "MUMBAI"}
    by_mongo_id: if True, treat first arg as ObjectId; else as order_id string.
    """
    query = ({"_id": order_id_or_mongo_id} if by_mongo_id
             else {"order_id": order_id_or_mongo_id})

    update = dict(fields)
    update["updated_at"] = datetime.now()

    result = orders_col.update_one(query, {"$set": update})
    _log(verbose,
         f"✅ matched={result.matched_count}, modified={result.modified_count}")
    return result


def update_high_value_orders(min_amount, new_service_level, verbose=False):
    """Bulk-upgrade shipping for orders with total_amount >= min_amount."""
    result = orders_col.update_many(
        {"total_amount": {"$gte": min_amount}, "deleted_at": None},
        {"$set": {
            "ship_service_level": new_service_level,
            "updated_at": datetime.now(),
        }},
    )
    _log(verbose,
         f"✅ {result.modified_count} high-value orders → '{new_service_level}'")
    return result


def update_orders_by_state(state, update_fields, verbose=False):
    """Update all orders shipped to a specific state."""
    payload = dict(update_fields)
    payload["updated_at"] = datetime.now()

    result = orders_col.update_many(
        {"shipping.state": state.upper(), "deleted_at": None},
        {"$set": payload},
    )
    _log(verbose, f"✅ {result.modified_count} orders updated in state: {state}")
    return result

def soft_delete_order(order_id_or_mongo_id, *, by_mongo_id=False, verbose=False):
    """Mark an order as deleted (sets deleted_at timestamp)."""
    query = ({"_id": order_id_or_mongo_id} if by_mongo_id
             else {"order_id": order_id_or_mongo_id})

    result = orders_col.update_one(
        query, {"$set": {"deleted_at": datetime.now()}}
    )
    _log(verbose, f"🗑️  Soft deleted: {order_id_or_mongo_id}")
    return result


def soft_delete_low_value_orders(max_amount, verbose=False):
    """Soft delete all active orders with total_amount < max_amount."""
    result = orders_col.update_many(
        {"total_amount": {"$lt": max_amount}, "deleted_at": None},
        {"$set": {"deleted_at": datetime.now()}},
    )
    _log(verbose,
         f"🗑️  Soft deleted {result.modified_count} orders under ₹{max_amount}")
    return result


def restore_order(order_id_or_mongo_id, *, by_mongo_id=False, verbose=False):
    """Undo a soft-delete by clearing deleted_at."""
    query = ({"_id": order_id_or_mongo_id} if by_mongo_id
             else {"order_id": order_id_or_mongo_id})

    result = orders_col.update_one(query, {"$set": {"deleted_at": None}})
    _log(verbose, f"♻️  Restored: {order_id_or_mongo_id}")
    return result

def hard_delete_order(order_id_or_mongo_id, *, by_mongo_id=False, verbose=False):
    """Permanently delete a single order."""
    query = ({"_id": order_id_or_mongo_id} if by_mongo_id
             else {"order_id": order_id_or_mongo_id})

    result = orders_col.delete_one(query)
    _log(verbose,
         f"❌ Hard deleted {result.deleted_count}: {order_id_or_mongo_id}")
    return result


def hard_delete_cancelled_orders(verbose=False):
    """Permanently delete all cancelled orders."""
    result = orders_col.delete_many({"status": "Cancelled"})
    _log(verbose, f"❌ Hard deleted {result.deleted_count} cancelled orders")
    return result


def hard_delete_old_orders(before_date, verbose=False):
    """Permanently delete orders dated before `before_date` (str or datetime)."""
    cutoff = _parse_date(before_date)
    result = orders_col.delete_many({"date": {"$lt": cutoff}})
    _log(verbose, f"❌ Hard deleted {result.deleted_count} orders before {cutoff:%Y-%m-%d}")
    return result


def hard_delete_zero_qty_items(verbose=False):
    """Permanently delete order_items where qty <= 0."""
    result = order_items_col.delete_many({"qty": {"$lte": 0}})
    _log(verbose, f"❌ Hard deleted {result.deleted_count} zero-qty items")
    return result

if __name__ == "__main__":
    print("=" * 60)
    print("TESTING CRUD OPERATIONS")
    print("=" * 60)

    # CREATE
    print("\n── CREATE ──")
    new_id = create_order({
        "order_id": "TEST-001",
        "date": "2024-01-15",
        "status": "Pending",
        "fulfilment": "Amazon",
        "total_amount": 999.99,
        "ship_city": "Delhi",
        "ship_state": "Delhi",
        "ship_postal_code": 110001,
        "promotions": ["PROMO-TEST-1", "PROMO-TEST-2"],
    }, verbose=True)

    # READ
    print("\n── READ ──")
    read_order_by_id("TEST-001", verbose=True)
    read_orders_by_amount_range(500, 1500, verbose=True)
    read_orders_by_status_list(["Shipped", "Shipped - Delivered to Buyer"],
                               verbose=True)
    read_orders_not_cancelled(verbose=True)

    # UPDATE
    print("\n── UPDATE ──")
    update_order_status("TEST-001", "Shipped", verbose=True)
    update_high_value_orders(1000, "Expedited", verbose=True)

    # SOFT DELETE + RESTORE
    print("\n── SOFT DELETE / RESTORE ──")
    soft_delete_order("TEST-001", verbose=True)
    restore_order("TEST-001", verbose=True)

    # HARD DELETE
    print("\n── HARD DELETE (test order) ──")
    hard_delete_order("TEST-001", verbose=True)

    print("\n✅ ALL CRUD OPERATIONS TESTED SUCCESSFULLY!")