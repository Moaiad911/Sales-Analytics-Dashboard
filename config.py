import os

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "amazon_sales")
SERVER_SELECTION_TIMEOUT_MS = int(os.getenv("MONGO_TIMEOUT_MS", "5000"))

BATCH_SIZE = int(os.getenv("BATCH_SIZE", "5000"))

MAX_DISPLAY_ROWS = int(os.getenv("MAX_DISPLAY_ROWS", "20000"))
PROGRESS_REPORT_EVERY = int(os.getenv("PROGRESS_REPORT_EVERY", "5000"))
APP_VERSION = "1.1"

COLLECTIONS = {
    "orders": "orders",
    "products": "products",
    "categories": "categories",
    "locations": "locations",
    "order_items": "order_items",
}