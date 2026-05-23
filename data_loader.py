from datetime import datetime

import pandas as pd

from db_connection import (
    orders_col,
    products_col,
    categories_col,
    locations_col,
    order_items_col,
)
from config import BATCH_SIZE

def _batch_insert(collection, docs, batch_size=BATCH_SIZE,
                  progress_cb=None, stage=""):
    """Insert `docs` into `collection` in chunks, reporting progress."""
    total = len(docs)
    if total == 0:
        return 0

    inserted = 0
    for i in range(0, total, batch_size):
        batch = docs[i:i + batch_size]
        collection.insert_many(batch, ordered=False)
        inserted += len(batch)
        if progress_cb:
            progress_cb(stage, inserted, total)
        else:
            print(f"   Inserted {inserted}/{total}...")
    return inserted


def _to_bool(value):
    """Robust boolean parsing for CSVs that mix True/'TRUE'/'true'/1."""
    if isinstance(value, bool):
        return value
    if pd.isna(value):
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ("true", "yes", "1", "y", "t")


def _split_promotions(raw):
    """Convert 'A,B, C' → ['A', 'B', 'C']; NaN/empty → []."""
    if pd.isna(raw):
        return []
    return [p.strip() for p in str(raw).split(",") if p.strip()]


REQUIRED_COLUMNS = {
    "Order ID", "Date", "Status", "Fulfilment", "Sales Channel ",
    "ship-service-level", "Style", "SKU", "Category", "Size", "ASIN",
    "Courier Status", "Qty", "currency", "Amount",
    "ship-city", "ship-state", "ship-postal-code", "ship-country",
    "promotion-ids", "B2B",
}


def load_and_clean_csv(file_path):
    print("📂 Reading CSV...")
    df = pd.read_csv(file_path, low_memory=False)
    print(f"   Raw rows: {len(df)}")

    # ── Validate required columns ──
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(
            f"CSV is missing required columns: {sorted(missing)}\n"
            f"   Found columns: {sorted(df.columns)}"
        )

    # ── Drop noise columns ──
    df.drop(
        columns=["index", "Unnamed: 22", "fulfilled-by"],
        inplace=True, errors="ignore",
    )

    # ── Rename to clean snake_case ──
    df.rename(columns={
        "Order ID": "order_id",
        "Date": "date",
        "Status": "status",
        "Fulfilment": "fulfilment",
        "Sales Channel ": "sales_channel",
        "ship-service-level": "ship_service_level",
        "Style": "style",
        "SKU": "sku",
        "Category": "category",
        "Size": "size",
        "ASIN": "asin",
        "Courier Status": "courier_status",
        "Qty": "qty",
        "currency": "currency",
        "Amount": "amount",
        "ship-city": "ship_city",
        "ship-state": "ship_state",
        "ship-postal-code": "ship_postal_code",
        "ship-country": "ship_country",
        "promotion-ids": "promotion_ids",
        "B2B": "is_b2b",
    }, inplace=True)

    # ── Drop full-row duplicates BEFORE creating list columns
    #    (lists aren't hashable, so drop_duplicates would fail later) ──
    df.drop_duplicates(inplace=True)

    # ── Clean / fill ──
    df["ship_city"]    = df["ship_city"].astype(str).str.strip().str.upper().fillna("UNKNOWN")
    df["ship_state"]   = df["ship_state"].astype(str).str.strip().str.upper().fillna("UNKNOWN")
    df["ship_country"] = df["ship_country"].astype(str).str.strip().str.upper().fillna("IN")
    df["ship_postal_code"] = df["ship_postal_code"].fillna(0).astype(int)
    df["amount"]         = df["amount"].fillna(0.0).astype(float)
    df["currency"]       = df["currency"].fillna("INR")
    df["courier_status"] = df["courier_status"].fillna("Unknown")
    df["qty"]            = df["qty"].fillna(0).astype(int)
    df["date"] = pd.to_datetime(df["date"], format="%m-%d-%y", errors="coerce")

    # ── Build list-valued promotions column ──
    df["promotions"] = df["promotion_ids"].apply(_split_promotions)
    df.drop(columns=["promotion_ids"], inplace=True)

    # ── Robust boolean parsing for B2B ──
    df["is_b2b"] = df["is_b2b"].apply(_to_bool)

    print(f"   Cleaned rows: {len(df)}")
    return df

def insert_categories(df, progress_cb=None):
    print("📦 Inserting categories...")
    categories = df["category"].dropna().unique()
    cat_docs = [
        {"name": cat, "description": f"Amazon {cat} category"}
        for cat in categories
    ]

    categories_col.drop()
    _batch_insert(categories_col, cat_docs,
                  progress_cb=progress_cb, stage="categories")

    cat_map = {doc["name"]: doc["_id"] for doc in categories_col.find()}
    print(f"   ✅ {len(cat_map)} categories inserted")
    return cat_map

def insert_locations(df, progress_cb=None):
    print("📍 Inserting locations...")
    location_df = (
        df[["ship_city", "ship_state", "ship_postal_code", "ship_country"]]
        .drop_duplicates()
        .rename(columns={
            "ship_city": "city",
            "ship_state": "state",
            "ship_postal_code": "postal_code",
            "ship_country": "country",
        })
    )
    loc_docs = location_df.to_dict(orient="records")

    locations_col.drop()
    _batch_insert(locations_col, loc_docs,
                  progress_cb=progress_cb, stage="locations")

    loc_map = {
        (doc["city"], doc["state"], doc["postal_code"]): doc["_id"]
        for doc in locations_col.find()
    }
    print(f"   ✅ {len(loc_map)} locations inserted")
    return loc_map

def insert_products(df, cat_map, progress_cb=None):
    print("🛍️  Inserting products...")
    product_df = df[["style", "sku", "asin", "category", "size"]] \
        .drop_duplicates(subset=["sku"])

    prod_docs = [
        {
            "style":         row["style"],
            "sku":           row["sku"],
            "asin":          row["asin"],
            "category_id":   cat_map.get(row["category"]),
            "category_name": row["category"],
            "size":          row["size"],
        }
        for row in product_df.to_dict(orient="records")
    ]

    products_col.drop()
    _batch_insert(products_col, prod_docs,
                  progress_cb=progress_cb, stage="products")

    prod_map = {doc["sku"]: doc["_id"] for doc in products_col.find()}
    print(f"   ✅ {len(prod_map)} products inserted")
    return prod_map

def insert_orders_and_items(df, loc_map, prod_map, progress_cb=None):
    print("📝 Building orders + order_items in one pass...")
    now = datetime.now()
    order_docs = []
    item_docs = []

    for row in df.to_dict(orient="records"):
        loc_key = (row["ship_city"], row["ship_state"], row["ship_postal_code"])

        order_docs.append({
            "order_id":           row["order_id"],
            "date":               row["date"],
            "status":             row["status"],
            "fulfilment":         row["fulfilment"],
            "sales_channel":      row["sales_channel"],
            "ship_service_level": row["ship_service_level"],
            "courier_status":     row["courier_status"],
            "currency":           row["currency"],
            "total_amount":       float(row["amount"]),
            "is_b2b":             bool(row["is_b2b"]),
            "location_id":        loc_map.get(loc_key),

            # One-to-One embedded sub-document
            "shipping": {
                "city":        row["ship_city"],
                "state":       row["ship_state"],
                "postal_code": row["ship_postal_code"],
                "country":     row["ship_country"],
            },

            # Embedded array
            "promotions": row["promotions"],

            # Soft-delete pattern (matches crud_operations + GUI)
            "created_at": now,
            "deleted_at": None,
        })

        item_docs.append({
            "order_id":   row["order_id"],
            "product_id": prod_map.get(row["sku"]),
            "sku":        row["sku"],
            "qty":        int(row["qty"]),
            "amount":     float(row["amount"]),
        })

    print(f"📝 Inserting {len(order_docs):,} orders...")
    orders_col.drop()
    _batch_insert(orders_col, order_docs,
                  progress_cb=progress_cb, stage="orders")

    print(f"🔗 Inserting {len(item_docs):,} order_items (junction)...")
    order_items_col.drop()
    _batch_insert(order_items_col, item_docs,
                  progress_cb=progress_cb, stage="order_items")



def run_loader(file_path, progress_cb=None):

    df = load_and_clean_csv(file_path)
    cat_map  = insert_categories(df, progress_cb=progress_cb)
    loc_map  = insert_locations(df, progress_cb=progress_cb)
    prod_map = insert_products(df, cat_map, progress_cb=progress_cb)
    insert_orders_and_items(df, loc_map, prod_map, progress_cb=progress_cb)
    print("\n🎉 ALL DATA LOADED SUCCESSFULLY!")


if __name__ == "__main__":
    run_loader("Amazon Sales Report.csv")