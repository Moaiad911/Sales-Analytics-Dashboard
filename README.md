# Sales Analytics Dashboard

A comprehensive **Big Data** desktop application for analyzing sales data using **Python** and **MongoDB**. Built as a semester project for the IS Application Development course.

## Features

**Data Pipeline**
- Load large-scale sales records from CSV into MongoDB
- Automated data cleaning, normalization, and transformation
- Batch insertion with progress reporting
- 5 normalized collections: orders, products, categories, locations, order_items

**CRUD Operations**
- Create, Read, Update, Delete with both soft-delete and hard-delete patterns
- Flexible querying with projections, sorting, pagination
- Bulk update operations
- Soft-delete with restore capability

**Analytics & Aggregation**
- Revenue breakdown by order status
- Top locations by order volume
- Monthly revenue trends
- Most-used promotions ranking
- B2B vs B2C comparison
- 8 pre-built aggregation pipelines

**Search & Filtering**
- Advanced multi-field search (order ID, date range, amount range, city, state, etc.)
- Quick status/fulfilment/B2B filtering
- Regex-based partial matching

**MongoDB Relationships**
- One-to-One (embedded shipping address in orders)
- One-to-Many (category -> products, location -> orders)
- Many-to-Many (orders <-> products via order_items junction table)
- `$lookup` JOIN demos across collections

**Desktop UI (Tkinter)**
- Modern dark-themed dashboard
- Sortable tables with alternating row colors
- Real-time status bar with connection indicators
- Modal dialogs for search, filter, CRUD operations
- Built-in mongosh query console
- Relationship schema viewer

**Database Performance**
- 12 indexes including single-field, compound, multi-key, unique, and embedded-field indexes
- Index performance benchmarking demo
- Foreign-key indexes for `$lookup` speed

## Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core language |
| MongoDB (PyMongo) | NoSQL database |
| Pandas / NumPy | Data processing & cleaning |
| Matplotlib / Plotly / Seaborn | Visualization |
| Prophet | Time-series forecasting |
| scikit-learn | Machine learning |
| Tkinter | Desktop GUI |
| statsmodels | Statistical analysis |

## Project Structure

```
├── app.py                     # Main application (GUI dashboard)
├── config.py                  # Configuration & constants
├── db_connection.py           # MongoDB connection management
├── data_loader.py             # CSV -> MongoDB pipeline
├── crud_operations.py         # CRUD operations
├── queries.py                 # Query functions
├── aggregation_pipelines.py   # MongoDB aggregation pipelines
├── aggregations.py            # Aggregation helpers
├── indexes.py                 # Index management & performance demo
├── relationships.py           # Relationship schema viewer
├── map_reduce.py              # Map-reduce operations
├── ui/
│   ├── __init__.py
│   ├── theme.py               # Dark-theme color palette & ttk styles
│   └── widgets.py             # Reusable UI widgets
└── requirements.txt           # Python dependencies
```

## Getting Started

### Prerequisites

- Python 3.10+
- MongoDB (local or Atlas)

### Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/sales-analytics-dashboard.git
cd sales-analytics-dashboard

# Install dependencies
pip install -r requirements.txt
```

### Configuration

Set environment variables (or use defaults):

| Variable | Default | Description |
|---|---|---|
| `MONGO_URI` | `mongodb://localhost:27017/` | MongoDB connection URI |
| `DB_NAME` | `amazon_sales` | Database name |
| `MONGO_TIMEOUT_MS` | `5000` | Connection timeout |
| `BATCH_SIZE` | `5000` | CSV batch insert size |
| `MAX_DISPLAY_ROWS` | `20000` | Max rows in table |

### Usage

```bash
# Start the dashboard
python app.py

# Load CSV data (from the app dashboard, click "Load CSV")
# Or programmatically:
python data_loader.py
```

### Data

The app expects a sales report CSV with columns such as:
`Order ID`, `Date`, `Status`, `Fulfilment`, `Sales Channel`, `ship-service-level`, `Style`, `SKU`, `Category`, `Size`, `ASIN`, `Courier Status`, `Qty`, `currency`, `Amount`, `ship-city`, `ship-state`, `ship-postal-code`, `ship-country`, `promotion-ids`, `B2B`

These can be adapted to match any dataset schema.

## License

This project is for educational purposes.
