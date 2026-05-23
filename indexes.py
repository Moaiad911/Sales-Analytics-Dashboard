import time

import pymongo
from pymongo.errors import OperationFailure

from db_connection import (
    orders_col,
    products_col,
    categories_col,
    locations_col,
    order_items_col,
)

ASC = pymongo.ASCENDING
DESC = pymongo.DESCENDING

def _index_specs():
    return [
        # ── Course-required types ──
        (orders_col, "order_id", {}, "1️⃣  Single-field on orders.order_id"),
        (orders_col, [("status", ASC), ("total_amount", DESC)], {},
            "2️⃣  Compound on orders(status, total_amount)"),
        (orders_col, "promotions", {},
            "3️⃣  Multi-key on orders.promotions (array)"),
        (orders_col, "shipping.city", {},
            "4️⃣  Embedded-field on orders.shipping.city"),
        (products_col, "sku", {"unique": True},
            "5️⃣  Unique on products.sku"),

        # ── Practical indexes the GUI / aggregations rely on ──
        (orders_col, [("deleted_at", ASC), ("total_amount", DESC)], {},
            "6️⃣  Compound on orders(deleted_at, total_amount)  — main GUI query"),
        (orders_col, "date", {},
            "7️⃣  Single-field on orders.date  — monthly trends & date search"),
        (orders_col, "shipping.state", {},
            "8️⃣  Embedded-field on orders.shipping.state  — state revenue queries"),

        # ── Foreign-key indexes (speed up $lookup) ──
        (products_col,    "category_id", {}, "9️⃣  FK on products.category_id"),
        (orders_col,      "location_id", {}, "🔟  FK on orders.location_id"),
        (order_items_col, "order_id",    {}, "1️⃣1️⃣  FK on order_items.order_id"),
        (order_items_col, "product_id",  {}, "1️⃣2️⃣  FK on order_items.product_id"),
    ]
    
def create_all_indexes(verbose=True):
    if verbose:
        print("=" * 60)
        print("CREATING INDEXES")
        print("=" * 60)

    created, skipped, failed = 0, 0, 0

    for col, keys, opts, label in _index_specs():
        try:
            col.create_index(keys, **opts)
            created += 1
            if verbose:
                print(f"   ✅ {label}")
        except OperationFailure as e:
            # Most common cause: pre-existing index with conflicting opts
            failed += 1
            if verbose:
                print(f"   ⚠️  {label}  → {e}")
        except Exception as e:
            failed += 1
            if verbose:
                print(f"   ❌ {label}  → {e}")

    if verbose:
        print(f"\n   Summary: {created} created/ensured, {failed} failed")
        _print_all_indexes()

    return {"created": created, "skipped": skipped, "failed": failed}


def drop_all_indexes(verbose=True):
    if verbose:
        print("=" * 60)
        print("DROPPING ALL INDEXES (except _id)")
        print("=" * 60)

    for col in (orders_col, products_col, categories_col,
                locations_col, order_items_col):
        try:
            col.drop_indexes()
            if verbose:
                print(f"   🗑️  Dropped indexes on {col.name}")
        except Exception as e:
            if verbose:
                print(f"   ❌ {col.name}: {e}")


def _format_keys(keys_doc):
    parts = []
    for field, direction in keys_doc.items():
        if direction == 1:
            parts.append(f"{field}↑")
        elif direction == -1:
            parts.append(f"{field}↓")
        else:
            parts.append(f"{field}={direction}")
    return ", ".join(parts)


def _print_all_indexes():
    print("\n" + "=" * 60)
    print("ALL INDEXES BY COLLECTION")
    print("=" * 60)

    for col in (orders_col, products_col, categories_col,
                locations_col, order_items_col):
        print(f"\n📦 {col.name}:")
        for idx_name, idx_info in col.index_information().items():
            keys = dict(idx_info["key"])
            unique = " (UNIQUE)" if idx_info.get("unique") else ""
            print(f"   📌 {idx_name}: {_format_keys(keys)}{unique}")

def demonstrate_index_performance():
    print("\n" + "=" * 60)
    print("INDEX PERFORMANCE DEMO  —  shipping.city + status")
    print("=" * 60)

    query = {"shipping.city": "MUMBAI", "status": "Shipped"}

    # ── 1. Drop the relevant index (if it exists) ──
    try:
        orders_col.drop_index("shipping.city_1")
        print("   🗑️  Dropped index orders.shipping.city")
    except OperationFailure:
        print("   (no existing index on shipping.city to drop)")

    # ── 2. Time WITHOUT index ──
    t0 = time.perf_counter()
    no_idx_count = orders_col.count_documents(query)
    t_no_idx = time.perf_counter() - t0

    no_idx_plan = orders_col.find(query).explain()
    no_idx_stage = _winning_stage(no_idx_plan)

    # ── 3. Recreate index ──
    orders_col.create_index("shipping.city")

    # ── 4. Time WITH index ──
    t0 = time.perf_counter()
    idx_count = orders_col.count_documents(query)
    t_idx = time.perf_counter() - t0

    idx_plan = orders_col.find(query).explain()
    idx_stage = _winning_stage(idx_plan)

    # ── 5. Report ──
    print(f"\n   Query: {query}")
    print(f"   Result count: {idx_count}  (matches without-index count: {no_idx_count})")
    print(f"\n   ⛔ Without index: {t_no_idx:.4f}s   plan stage: {no_idx_stage}")
    print(f"   ✅ With index:    {t_idx:.4f}s   plan stage: {idx_stage}")

    if t_idx > 0:
        speedup = t_no_idx / t_idx
        print(f"\n   🚀 Speedup: {speedup:.1f}x")


def _winning_stage(explain_doc):
    """Walk the winningPlan tree and return a 'stage > inputStage > ...' summary."""
    plan = explain_doc.get("queryPlanner", {}).get("winningPlan", {})
    stages = []
    while plan:
        stage = plan.get("stage", "?")
        if "indexName" in plan:
            stage += f"({plan['indexName']})"
        stages.append(stage)
        plan = plan.get("inputStage")
    return " → ".join(stages) if stages else "N/A"


if __name__ == "__main__":
    create_all_indexes()
    demonstrate_index_performance()