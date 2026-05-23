import json
from bson import json_util

from db_connection import orders_col
import aggregation_pipelines as pipelines

def print_results(title, results, preview=10):
    print(f"\n{'═' * 60}")
    print(f"📊 {title}")
    print(f"{'═' * 60}")

    if not results:
        print("   (no results)")
        return

    for doc in results[:preview]:
        # json_util handles ObjectId, datetime, etc.
        print(f"   {json.loads(json_util.dumps(doc))}")
    if len(results) > preview:
        print(f"   ... and {len(results) - preview} more results")

PIPELINE_RUNS = [
    ("revenue_by_status", "Pipeline 1: Revenue by Status (excl. Cancelled)", {}),
    ("top_cities",        "Pipeline 2: Top 10 Cities by Order Volume",       {"limit": 10}),
    ("monthly_sales",     "Pipeline 3: Monthly Sales Trend",                  {}),
    ("top_promotions",    "Pipeline 4: Top 10 Promotions by Usage",          {"limit": 10}),
    ("b2b_vs_b2c",        "Pipeline 5: B2B vs B2C Comparison",                {}),
]


def run_pipeline(registry_key, title=None, **kwargs):
    builder = pipelines.ALL_PIPELINES[registry_key]
    pipeline = builder(**kwargs)
    results = list(orders_col.aggregate(pipeline))
    print_results(title or registry_key, results)
    return results


def run_all_pipelines():
    print("🚀 Running all 5 Aggregation Pipelines...\n")
    for key, title, kwargs in PIPELINE_RUNS:
        run_pipeline(key, title=title, **kwargs)
    print("\n✅ All pipelines completed!")

def pipeline_1_revenue_by_status():
    return run_pipeline("revenue_by_status", PIPELINE_RUNS[0][1])


def pipeline_2_top_cities():
    return run_pipeline("top_cities", PIPELINE_RUNS[1][1], limit=10)


def pipeline_3_monthly_sales():
    return run_pipeline("monthly_sales", PIPELINE_RUNS[2][1])


def pipeline_4_promotion_analysis():
    return run_pipeline("top_promotions", PIPELINE_RUNS[3][1], limit=10)


def pipeline_5_b2b_vs_b2c():
    return run_pipeline("b2b_vs_b2c", PIPELINE_RUNS[4][1])


if __name__ == "__main__":
    run_all_pipelines()