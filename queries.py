from db_connection import orders_col, products_col

ACTIVE = {"deleted_at": None}


def _merge(extra):
    """Combine the soft-delete filter with extra clauses."""
    return {**ACTIVE, **extra}


def _sample_order_id():
    """Pick a real order_id from the DB for the indexing demos."""
    doc = orders_col.find_one(ACTIVE, {"order_id": 1})
    return doc["order_id"] if doc else None


def _summarize_explain(explain_doc):
    """Extract just the useful bits from an explain() result."""
    plan = explain_doc.get("queryPlanner", {}).get("winningPlan", {})
    stages = []
    index_name = None
    while plan:
        stage = plan.get("stage", "?")
        stages.append(stage)
        if "indexName" in plan and not index_name:
            index_name = plan["indexName"]
        plan = plan.get("inputStage")

    stats = explain_doc.get("executionStats", {})
    return {
        "winning_plan":   " → ".join(stages) or "N/A",
        "index_used":     index_name or "(none — COLLSCAN)",
        "docs_examined":  stats.get("totalDocsExamined", "n/a"),
        "keys_examined":  stats.get("totalKeysExamined", "n/a"),
        "execution_ms":   stats.get("executionTimeMillis", "n/a"),
    }

def run_all_queries(print_results=True):
    sample_id = _sample_order_id()
    results = {}

    # ── SELECTION ──
    results["Q1"] = orders_col.find_one(ACTIVE)

    results["Q2"] = list(orders_col.find(
        ACTIVE,
        {"order_id": 1, "status": 1, "total_amount": 1, "_id": 0},
    ).limit(5))

    results["Q3"] = list(orders_col.find(
        _merge({"shipping.city": "MUMBAI"}),
        {"order_id": 1, "shipping.city": 1, "total_amount": 1, "_id": 0},
    ).limit(5))

    results["Q4"] = products_col.find_one({"category_name": "Set"})

    results["Q5"] = list(orders_col.find(
        ACTIVE,
        {"order_id": 1, "total_amount": 1, "_id": 0},
    ).sort("total_amount", -1).skip(5).limit(10))

    # Q25 — moved here from the bottom (it's a selection query, not MR)
    results["Q25"] = list(orders_col.find(
        _merge({"is_b2b": True}),
        {"order_id": 1, "total_amount": 1, "shipping.city": 1, "_id": 0},
    ).sort("total_amount", -1).limit(5))

    # ── COMPARISON ──
    results["Q6"]  = orders_col.count_documents(_merge({"total_amount": {"$gt":  1000}}))
    results["Q7"]  = orders_col.count_documents(_merge({"total_amount": {"$gte": 500}}))
    results["Q8"]  = orders_col.count_documents(_merge({"total_amount": {"$lt":  100}}))
    results["Q9"]  = orders_col.count_documents(_merge({"total_amount": {"$lte": 200}}))
    results["Q10"] = orders_col.count_documents(_merge({"status":       {"$ne":  "Cancelled"}}))
    results["Q11"] = orders_col.count_documents(_merge({
        "status": {"$in": ["Shipped", "Shipped - Delivered to Buyer"]}
    }))
    results["Q12"] = orders_col.count_documents(_merge({
        "shipping.city": {"$nin": ["MUMBAI", "DELHI"]}
    }))

    # ── LOGICAL ──
    results["Q13"] = orders_col.count_documents(_merge({
        "$and": [
            {"status": "Shipped"},
            {"total_amount": {"$gt": 500}},
        ],
    }))
    results["Q14"] = orders_col.count_documents(_merge({
        "$or": [
            {"shipping.city": "MUMBAI"},
            {"total_amount": {"$gt": 2000}},
        ],
    }))
    results["Q15"] = orders_col.count_documents(_merge({
        "total_amount": {"$not": {"$gt": 1000}},
    }))
    results["Q16"] = orders_col.count_documents(_merge({
        "$and": [
            {"$or": [
                {"status": "Shipped"},
                {"status": "Shipped - Delivered to Buyer"},
            ]},
            {"total_amount": {"$gt": 300}},
        ],
    }))
    results["Q17"] = orders_col.count_documents(_merge({
        "$and": [
            {"status": {"$ne": "Cancelled"}},
            {"is_b2b": {"$ne": True}},
        ],
    }))

    # ── INDEXING ──
    if sample_id:
        results["Q18"] = orders_col.find_one({"order_id": sample_id})
        results["Q19"] = list(orders_col.find(
            _merge({"status": "Shipped", "total_amount": {"$gte": 500}}),
            {"order_id": 1, "status": 1, "total_amount": 1, "_id": 0},
        ).limit(5))
        results["Q20"] = _summarize_explain(
            orders_col.find({"order_id": sample_id}).explain()
        )
    else:
        results["Q18"] = results["Q19"] = results["Q20"] = "(no orders in DB)"

    # ── AGGREGATION ──
    results["Q21"] = list(orders_col.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": "$status", "total_revenue": {"$sum": "$total_amount"}}},
        {"$sort": {"total_revenue": -1}},
    ]))

    results["Q22"] = list(orders_col.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": "$shipping.city", "avg_amount": {"$avg": "$total_amount"}}},
        {"$sort": {"avg_amount": -1}},
        {"$limit": 5},
    ]))

    results["Q23"] = list(orders_col.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": "$shipping.state", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]))

    # ── GROUPING (by fulfilment) ──
    results["Q24"] = list(orders_col.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": "$fulfilment", "count": {"$sum": 1}}},
        {"$project": {"fulfilment": "$_id", "count": 1, "_id": 0}},
    ]))

    if print_results:
        _pretty_print(results)

    return results

_LABELS = {
    "Q1":  "find_one",
    "Q2":  "find with projection (limit 5)",
    "Q3":  "Orders from MUMBAI (limit 5)",
    "Q4":  "find_one product where category_name='Set'",
    "Q5":  "Sort + skip + limit",
    "Q6":  "$gt   — total_amount > 1000",
    "Q7":  "$gte  — total_amount >= 500",
    "Q8":  "$lt   — total_amount < 100",
    "Q9":  "$lte  — total_amount <= 200",
    "Q10": "$ne   — status != 'Cancelled'",
    "Q11": "$in   — status in [Shipped, Delivered]",
    "Q12": "$nin  — city NOT in [MUMBAI, DELHI]",
    "Q13": "$and  — Shipped AND amount > 500",
    "Q14": "$or   — MUMBAI OR amount > 2000",
    "Q15": "$not  — NOT(amount > 1000)",
    "Q16": "$and + $or — combined logical",
    "Q17": "$and + $ne — not cancelled AND not B2B",
    "Q18": "Indexed lookup on order_id",
    "Q19": "Compound index lookup (status + amount)",
    "Q20": "Explain plan summary",
    "Q21": "Aggregation — revenue by status",
    "Q22": "Aggregation — avg order by city (top 5)",
    "Q23": "Aggregation — orders per state (top 10)",
    "Q24": "Aggregation — orders by fulfilment",
    "Q25": "Top 5 highest-value B2B orders",
}


def _pretty_print(results):
    print("\n" + "=" * 60)
    print("ALL 25 QUERY RESULTS")
    print("=" * 60)

    for key in sorted(results, key=lambda k: int(k[1:])):
        val = results[key]
        label = _LABELS.get(key, "")
        print(f"\n{'─' * 50}")
        print(f"📌 {key}: {label}")

        if isinstance(val, list):
            for item in val[:3]:
                print(f"   {item}")
            if len(val) > 3:
                print(f"   ... and {len(val) - 3} more")
        elif isinstance(val, dict):
            for k, v in val.items():
                print(f"   {k}: {v}")
        else:
            print(f"   {val}")


if __name__ == "__main__":
    run_all_queries()