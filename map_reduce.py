from bson.code import Code
from pymongo.errors import OperationFailure

from db_connection import db, orders_col
import aggregation_pipelines as pipelines


def run_mapreduce_demo(*, title, mapper, reducer, out, agg_pipeline,
                       formatter, finalizer=None, top_n=None):
    
    print("\n" + "=" * 60)
    print(f"📊 {title}")
    print("=" * 60)

    # ── 1. Map-Reduce ──
    print("\n   Map-Reduce Results"
          + (f" (Top {top_n})" if top_n else "") + ":")
    try:
        cmd = {"map": mapper, "reduce": reducer, "out": out}
        if finalizer is not None:
            cmd["finalize"] = finalizer
        db.command("mapReduce", "orders", **cmd)

        cursor = db[out].find()
        if top_n:
            cursor = cursor.sort("value", -1).limit(top_n)
        for doc in cursor:
            print(f"   {formatter(doc)}")

        # Tidy up: drop the temp collection so it doesn't linger
        db[out].drop()

    except OperationFailure as e:
        print(f"   ⚠️  mapReduce failed (likely deprecated/disabled on this server): {e}")
    except Exception as e:
        print(f"   ❌ mapReduce error: {e}")

    # ── 2. Equivalent aggregation pipeline ──
    print("\n   Equivalent Aggregation Pipeline"
          + (f" (Top {top_n})" if top_n else "") + ":")
    try:
        for doc in orders_col.aggregate(agg_pipeline):
            print(f"   {formatter(doc)}")
    except Exception as e:
        print(f"   ❌ aggregation error: {e}")

def _fmt_status_count(doc):
    # MR doc: {_id: 'Shipped', value: 1234.0}
    # Agg doc: {_id: 'Shipped', count: 1234}
    key = doc.get("_id", "?")
    val = int(doc.get("value", doc.get("count", 0)))
    return f"Status: {str(key):40s} → Count: {val}"


def _fmt_state_revenue(doc):
    # MR doc: {_id: 'MAHARASHTRA', value: 1234567.89}
    # Agg doc: {_id: 'MAHARASHTRA', total_revenue: 1234567.89}
    key = doc.get("_id", "?")
    val = doc.get("value", doc.get("total_revenue", 0))
    return f"State: {str(key):25s} → Revenue: ₹{val:,.2f}"


def _fmt_fulfilment_avg(doc):
    # MR doc: {_id: 'Amazon', value: {total, count, average}}
    # Agg doc: {fulfilment, total, count, average}
    if "value" in doc:                              # MR shape
        key = doc["_id"]
        v = doc["value"]
        total, count, average = v["total"], int(v["count"]), v["average"]
    else:                                           # agg shape
        key     = doc["fulfilment"]
        total   = doc["total"]
        count   = doc["count"]
        average = doc["average"]
    return (f"Fulfilment: {str(key):15s} → "
            f"Total: ₹{total:,.2f}, "
            f"Count: {count}, "
            f"Average: ₹{average:,.2f}")

def mapreduce_job1_count_by_status():
    mapper = Code("""
        function() {
            if (this.status) emit(this.status, 1);
        }
    """)
    reducer = Code("""
        function(key, values) { return Array.sum(values); }
    """)

    run_mapreduce_demo(
        title="MR Job 1: Count Orders by Status",
        mapper=mapper,
        reducer=reducer,
        out="mr_status_count",
        agg_pipeline=pipelines.count_by_status(),
        formatter=_fmt_status_count,
    )

def mapreduce_job2_revenue_by_state():
    mapper = Code("""
        function() {
            if (this.shipping && this.shipping.state) {
                emit(this.shipping.state, this.total_amount || 0);
            }
        }
    """)
    reducer = Code("""
        function(key, values) { return Array.sum(values); }
    """)

    run_mapreduce_demo(
        title="MR Job 2: Total Revenue by State",
        mapper=mapper,
        reducer=reducer,
        out="mr_revenue_by_state",
        agg_pipeline=pipelines.revenue_by_state(limit=10),
        formatter=_fmt_state_revenue,
        top_n=10,
    )

def mapreduce_job3_avg_by_fulfilment():
    mapper = Code("""
        function() {
            if (this.fulfilment) {
                emit(this.fulfilment, {
                    total: this.total_amount || 0,
                    count: 1
                });
            }
        }
    """)
    reducer = Code("""
        function(key, values) {
            var result = { total: 0, count: 0 };
            values.forEach(function(v) {
                result.total += v.total;
                result.count += v.count;
            });
            return result;
        }
    """)
    finalizer = Code("""
        function(key, reducedValue) {
            reducedValue.average = reducedValue.count > 0
                ? reducedValue.total / reducedValue.count
                : 0;
            return reducedValue;
        }
    """)

    run_mapreduce_demo(
        title="MR Job 3: Average Order Value by Fulfilment (with finalize)",
        mapper=mapper,
        reducer=reducer,
        out="mr_avg_by_fulfilment",
        agg_pipeline=pipelines.avg_by_fulfilment(),
        formatter=_fmt_fulfilment_avg,
        finalizer=finalizer,
    )

def run_all_mapreduce():
    print("🚀 Running all 3 Map-Reduce Jobs...\n")
    print("⚠️  Note: mapReduce is deprecated as of MongoDB 5.0.")
    print("   Each job is paired with its equivalent aggregation pipeline.\n")

    mapreduce_job1_count_by_status()
    mapreduce_job2_revenue_by_state()
    mapreduce_job3_avg_by_fulfilment()

    print("\n✅ All Map-Reduce jobs completed!")


if __name__ == "__main__":
    run_all_mapreduce()