from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError, ConnectionFailure

from config import (
    MONGO_URI,
    DB_NAME,
    SERVER_SELECTION_TIMEOUT_MS,
    COLLECTIONS,
)

client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS,
)

db = client[DB_NAME]
orders_col = db[COLLECTIONS["orders"]]
products_col = db[COLLECTIONS["products"]]
categories_col = db[COLLECTIONS["categories"]]
locations_col = db[COLLECTIONS["locations"]]
order_items_col = db[COLLECTIONS["order_items"]]


def test_connection():
    
    try:
        client.admin.command("ping")
        return True, f"✅ Connected to MongoDB at {MONGO_URI} (db: {DB_NAME})"
    except ServerSelectionTimeoutError as e:
        return False, f"❌ MongoDB not reachable within timeout: {e}"
    except ConnectionFailure as e:
        return False, f"❌ MongoDB connection failed: {e}"
    except Exception as e:
        return False, f"❌ Unexpected connection error: {e}"


def close_connection():
    """Cleanly close the MongoClient (call on app exit)."""
    try:
        client.close()
    except Exception:
        pass


if __name__ == "__main__":
    ok, msg = test_connection()
    print(msg)