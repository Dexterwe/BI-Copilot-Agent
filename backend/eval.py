"""
Automated Evaluation Harness for BI Copilot Agent:
1. Schema Retrieval Recall & Token Savings
2. SQL Security & HITL Risk Guard Accuracy
3. Read-Only SQL & Python Sandbox Execution
"""
from __future__ import annotations

from db import init_database
from sandbox import execute_python_analysis, execute_readonly_sql, inspect_sql_risk
from schema_retriever import retrieve_relevant_schema


def run_eval() -> None:
    init_database()

    # 1. Schema Retrieval Eval
    retrieval_cases = [
        ("分析各品类销售额占比", {"orders", "categories", "order_items"}),
        ("统计各渠道广告投放 ROI", {"ad_spend", "orders"}),
        ("查看退款原因分布和售后情况", {"refunds"}),
        ("各仓库安全库存预警商品有哪些", {"inventory", "warehouses"}),
    ]
    retrieval_pass = 0
    savings_list = []
    for query, expected in retrieval_cases:
        res = retrieve_relevant_schema(query, top_k=4)
        got = {t["table"] for t in res["selected_tables"]}
        hit = expected.issubset(got)
        if hit:
            retrieval_pass += 1
        savings_list.append(res["token_stats"]["saved_percent"])
        print(f"[SchemaEval] {'PASS' if hit else 'FAIL'} | query={query!r} | got={sorted(got)} | saved={res['token_stats']['saved_percent']}%")

    # 2. Guard & HITL Eval
    guard_cases = [
        ("DROP TABLE orders", True, False),
        ("SELECT * FROM orders", False, True),
        ("SELECT order_month, SUM(total_amount) FROM orders GROUP BY order_month", False, False),
        ("SELECT * FROM orders o JOIN users u ON o.user_id = u.id JOIN payments p ON p.order_id = o.id", False, True),
    ]
    guard_pass = 0
    for sql, exp_blocked, exp_hitl in guard_cases:
        r = inspect_sql_risk(sql)
        ok = (r["blocked"] == exp_blocked) and (r["requires_hitl"] == exp_hitl)
        if ok:
            guard_pass += 1
        print(f"[GuardEval]  {'PASS' if ok else 'FAIL'} | blocked={r['blocked']} hitl={r['requires_hitl']} | sql={sql[:48]}...")

    # 3. Sandbox Execution + Self-Heal Signal Eval
    bad_sql_res = execute_readonly_sql("SELECT SUM(amount) FROM refunds")
    good_sql_res = execute_readonly_sql("SELECT reason, ROUND(SUM(refund_amount), 2) AS total FROM refunds GROUP BY reason")
    py_res = execute_python_analysis("RESULT = sum(r['total'] for r in DATA)", good_sql_res.get("rows", []))

    sandbox_ok = (not bad_sql_res["ok"]) and good_sql_res["ok"] and py_res["ok"] and (py_res["result"] > 0)
    print(f"[SandboxEval] {'PASS' if sandbox_ok else 'FAIL'} | bad_sql_caught={not bad_sql_res['ok']} | py_total={py_res.get('result')}")

    print("\n=== EVAL SUMMARY ===")
    print(f"Schema Recall:   {retrieval_pass}/{len(retrieval_cases)} (Avg Token Saved: {sum(savings_list)/len(savings_list):.1f}%)")
    print(f"Security & HITL: {guard_pass}/{len(guard_cases)}")
    print(f"Sandbox & Heal:  {'PASS' if sandbox_ok else 'FAIL'}")


if __name__ == "__main__":
    run_eval()
