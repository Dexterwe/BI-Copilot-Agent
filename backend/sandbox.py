from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

from db import get_readonly_connection

FORBIDDEN_SQL_KEYWORDS = (
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "ALTER",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "TRUNCATE",
    "CREATE",
    "REPLACE",
    "VACUUM",
)


def normalize_sql(sql: str) -> str:
    cleaned = sql.strip()
    # Strip markdown fences if model accidentally wrapped SQL
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip().rstrip(";").strip()


def inspect_sql_risk(sql: str) -> Dict[str, Any]:
    """
    Static SQL security & HITL risk analyzer.
    - Hard-blocks write/DDL operations and multi-statement injection.
    - Triggers HITL approval for full-table scans, cross-table unaggregated joins, or missing LIMIT on raw rows.
    """
    cleaned = normalize_sql(sql)
    upper = cleaned.upper()

    if not cleaned:
        return {"blocked": True, "requires_hitl": False, "risk_level": "blocked", "reason": "SQL 为空"}

    # Disallow multi-statement injection
    if ";" in cleaned:
        return {
            "blocked": True,
            "requires_hitl": False,
            "risk_level": "blocked",
            "reason": "安全策略拦截：禁止一次执行多条 SQL 语句",
        }

    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        return {
            "blocked": True,
            "requires_hitl": False,
            "risk_level": "blocked",
            "reason": "安全策略拦截：只读沙盒仅允许 SELECT / WITH 查询",
        }

    for kw in FORBIDDEN_SQL_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            return {
                "blocked": True,
                "requires_hitl": False,
                "risk_level": "blocked",
                "reason": f"安全策略拦截：检测到高危写操作关键字 `{kw}`",
            }

    has_agg = bool(re.search(r"\b(COUNT|SUM|AVG|MIN|MAX|GROUP\s+BY)\b", upper))
    has_limit = re.search(r"\bLIMIT\s+(\d+)\b", upper)
    limit_val = int(has_limit.group(1)) if has_limit else None
    join_count = len(re.findall(r"\bJOIN\b", upper))
    has_select_star = bool(re.search(r"SELECT\s+(?:[A-Z0-9_]+\.)?\*", upper))
    has_where = bool(re.search(r"\bWHERE\b", upper))

    # HITL Rule 1: Full detail dump without LIMIT or with huge LIMIT (> 200)
    if (has_select_star and not has_agg and (limit_val is None or limit_val > 100)) or (
        not has_agg and limit_val is None
    ):
        suggested = f"{cleaned} LIMIT 50" if limit_val is None else re.sub(r"\bLIMIT\s+\d+\b", "LIMIT 50", cleaned, flags=re.IGNORECASE)
        return {
            "blocked": False,
            "requires_hitl": True,
            "risk_level": "high",
            "reason": "检测到全量/大批量明细扫描（未使用聚合或 LIMIT 过大），可能触发慢查询或敏感数据全量导出",
            "suggested_safe_sql": suggested,
        }

    # HITL Rule 2: Multi-table cross join (>= 2 JOINs) without WHERE or LIMIT
    if join_count >= 2 and not has_where and (limit_val is None or limit_val > 200):
        suggested = f"{cleaned} LIMIT 50" if limit_val is None else cleaned
        return {
            "blocked": False,
            "requires_hitl": True,
            "risk_level": "high",
            "reason": f"检测到跨 {join_count + 1} 张表无条件关联查询，计算开销较高，需人工确认后执行",
            "suggested_safe_sql": suggested,
        }

    return {
        "blocked": False,
        "requires_hitl": False,
        "risk_level": "safe",
        "reason": "只读聚合/限流安全查询",
        "suggested_safe_sql": None,
    }


def execute_readonly_sql(sql: str, max_rows: int = 200) -> Dict[str, Any]:
    """Execute SQL inside strict SQLite read-only connection."""
    cleaned = normalize_sql(sql)
    risk = inspect_sql_risk(cleaned)
    if risk["blocked"]:
        return {"ok": False, "error": risk["reason"], "sql": cleaned}

    start = time.perf_counter()
    conn = None
    try:
        conn = get_readonly_connection()
        cur = conn.cursor()
        cur.execute(cleaned)
        rows_raw = cur.fetchmany(max_rows + 1)
        truncated = len(rows_raw) > max_rows
        if truncated:
            rows_raw = rows_raw[:max_rows]
        columns = [desc[0] for desc in cur.description] if cur.description else []
        rows = [dict(zip(columns, r)) for r in rows_raw]
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "ok": True,
            "sql": cleaned,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "elapsed_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "ok": False,
            "sql": cleaned,
            "error": f"SQLite 执行错误: {type(exc).__name__}: {exc}",
            "elapsed_ms": elapsed_ms,
        }
    finally:
        if conn is not None:
            conn.close()


ALLOWED_PYTHON_MODULES = {"json", "math", "statistics", "collections", "datetime", "itertools"}
FORBIDDEN_PYTHON_CALLS = {"eval", "exec", "open", "compile", "__import__", "input", "breakpoint"}


def _validate_python_ast(code: str) -> Optional[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"Python 语法错误: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_PYTHON_MODULES:
                    return f"沙盒安全拦截：禁止导入模块 `{alias.name}`"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in ALLOWED_PYTHON_MODULES:
                return f"沙盒安全拦截：禁止导入模块 `{node.module}`"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_PYTHON_CALLS:
                return f"沙盒安全拦截：禁止调用 `{node.func.id}()`"
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                return f"沙盒安全拦截：禁止访问双下划线属性 `{node.attr}`"
    return None


def execute_python_analysis(code: str, data_context: Any) -> Dict[str, Any]:
    """
    Execute statistical/analytical Python snippet in an isolated subprocess
    with AST validation and a 5s timeout.
    The code receives `DATA` (parsed JSON) and can assign `RESULT` or print to stdout.
    """
    err = _validate_python_ast(code)
    if err:
        return {"ok": False, "error": err}

    runner = (
        "import json, sys, math, statistics\n"
        "payload = json.loads(sys.stdin.read())\n"
        "DATA = payload.get('data', [])\n"
        "RESULT = None\n"
        + code
        + "\nprint('__RESULT_JSON__:' + json.dumps(RESULT, ensure_ascii=False, default=str))\n"
    )

    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", runner],
            input=json.dumps({"data": data_context}, ensure_ascii=False),
            capture_output=True,
            text=True,
            timeout=5,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        if proc.returncode != 0:
            return {
                "ok": False,
                "error": f"Python 沙盒运行报错:\n{proc.stderr.strip()}",
                "elapsed_ms": elapsed_ms,
            }

        stdout_lines = []
        result_obj = None
        for line in proc.stdout.splitlines():
            if line.startswith("__RESULT_JSON__:"):
                raw_json = line[len("__RESULT_JSON__:") :]
                result_obj = json.loads(raw_json)
            else:
                stdout_lines.append(line)

        return {
            "ok": True,
            "stdout": "\n".join(stdout_lines).strip(),
            "result": result_obj,
            "elapsed_ms": elapsed_ms,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Python 沙盒执行超时（>5s）"}
    except Exception as exc:
        return {"ok": False, "error": f"Python 沙盒异常: {exc}"}
