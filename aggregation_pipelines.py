def revenue_by_status(exclude_status="Cancelled"):
    return [
        {"$match": {
            "status": {"$ne": exclude_status},
            "deleted_at": None,
        }},
        {"$group": {
            "_id": "$status",
            "total_revenue": {"$sum": "$total_amount"},
            "avg_order_value": {"$avg": "$total_amount"},
            "order_count": {"$sum": 1},
            "max_order": {"$max": "$total_amount"},
            "min_order": {"$min": "$total_amount"},
        }},
        {"$sort": {"total_revenue": -1}},
        {"$project": {
            "status": "$_id",
            "total_revenue":   {"$round": ["$total_revenue", 2]},
            "avg_order_value": {"$round": ["$avg_order_value", 2]},
            "order_count": 1,
            "max_order":   {"$round": ["$max_order", 2]},
            "min_order":   {"$round": ["$min_order", 2]},
            "_id": 0,
        }},
    ]

def top_cities(limit=10):
    return [
        {"$match": {"deleted_at": None}},
        {"$group": {
            "_id": "$shipping.city",
            "total_orders":   {"$sum": 1},
            "total_revenue":  {"$sum": "$total_amount"},
            "avg_order_value":{"$avg": "$total_amount"},
        }},
        {"$sort": {"total_orders": -1}},
        {"$limit": limit},
        {"$project": {
            "city": "$_id",
            "total_orders": 1,
            "total_revenue":   {"$round": ["$total_revenue", 2]},
            "avg_order_value": {"$round": ["$avg_order_value", 2]},
            "_id": 0,
        }},
    ]

def monthly_sales():
    return [
        {"$match": {
            "total_amount": {"$gt": 0},
            "deleted_at": None,
        }},
        {"$group": {
            "_id": {
                "year":  {"$year":  "$date"},
                "month": {"$month": "$date"},
            },
            "monthly_revenue": {"$sum": "$total_amount"},
            "order_count":     {"$sum": 1},
            "avg_order_value": {"$avg": "$total_amount"},
        }},
        {"$sort": {"_id.year": 1, "_id.month": 1}},
        {"$project": {
            "year":  "$_id.year",
            "month": "$_id.month",
            "monthly_revenue": {"$round": ["$monthly_revenue", 2]},
            "order_count": 1,
            "avg_order_value": {"$round": ["$avg_order_value", 2]},
            "_id": 0,
        }},
    ]


def top_promotions(limit=10):
    return [
        {"$match": {
            "promotions": {"$ne": []},
            "deleted_at": None,
        }},
        {"$unwind": "$promotions"},
        {"$group": {
            "_id": "$promotions",
            "times_used":    {"$sum": 1},
            "total_revenue": {"$sum": "$total_amount"},
        }},
        {"$sort": {"times_used": -1}},
        {"$limit": limit},
        {"$project": {
            "promotion": "$_id",
            "times_used": 1,
            "total_revenue": {"$round": ["$total_revenue", 2]},
            "_id": 0,
        }},
    ]

def b2b_vs_b2c():
    return [
        {"$match": {"deleted_at": None}},
        {"$group": {
            "_id": "$is_b2b",
            "total_orders":   {"$sum": 1},
            "total_revenue":  {"$sum": "$total_amount"},
            "avg_order_value":{"$avg": "$total_amount"},
            "max_order":      {"$max": "$total_amount"},
            "min_order":      {"$min": "$total_amount"},
        }},
        {"$project": {
            "customer_type": {
                "$cond": {"if": "$_id", "then": "B2B", "else": "B2C"},
            },
            "is_b2b": "$_id",
            "total_orders": 1,
            "total_revenue":   {"$round": ["$total_revenue", 2]},
            "avg_order_value": {"$round": ["$avg_order_value", 2]},
            "max_order": {"$round": ["$max_order", 2]},
            "min_order": {"$round": ["$min_order", 2]},
            "_id": 0,
        }},
        {"$sort": {"total_revenue": -1}},
    ]

def count_by_status():
    return [
        {"$match": {"deleted_at": None}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]

def revenue_by_state(limit=10):
    return [
        {"$match": {
            "shipping.state": {"$ne": None},
            "deleted_at": None,
        }},
        {"$group": {
            "_id": "$shipping.state",
            "total_revenue": {"$sum": "$total_amount"},
        }},
        {"$sort": {"total_revenue": -1}},
        {"$limit": limit},
    ]


def avg_by_fulfilment():
    return [
        {"$match": {"deleted_at": None}},
        {"$group": {
            "_id": "$fulfilment",
            "total":   {"$sum": "$total_amount"},
            "count":   {"$sum": 1},
            "average": {"$avg": "$total_amount"},
        }},
        {"$project": {
            "fulfilment": "$_id",
            "total":   {"$round": ["$total", 2]},
            "count": 1,
            "average": {"$round": ["$average", 2]},
            "_id": 0,
        }},
    ]


ALL_PIPELINES = {
    "revenue_by_status": revenue_by_status,
    "top_cities":        top_cities,
    "monthly_sales":     monthly_sales,
    "top_promotions":    top_promotions,
    "b2b_vs_b2c":        b2b_vs_b2c,
    "count_by_status":   count_by_status,
    "revenue_by_state":  revenue_by_state,
    "avg_by_fulfilment": avg_by_fulfilment,
}