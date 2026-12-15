from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Optional

from openai import AsyncOpenAI

from sandbox import execute_python_analysis, execute_readonly_sql, inspect_sql_risk, normalize_sql
from schema_retriever import retrieve_relevant_schema

SYSTEM_PROMPT_TEMPLATE = """你是一名专业、严谨的企业级智能数据分析师（BI Copilot Agent）。
你面前的 SQLite 数据库只暴露了经动态检索裁剪后的相关表结构（Schema）：

{ddl_context}

你的工作准则：
1. **先查再答，严禁编造数字**：所有结论必须来自 `execute_sql` 或 `run_python_analysis` 的真实返回结果。
2. **SQL 规范**：
   - 使用 SQLite 语法（例如日期截取用 `substr(order_date, 1, 7)` 或直接用 `order_month`）。
   - 计算成交销售额/GMV 时，通常过滤 `status != 'cancelled'`（若关注净成交则过滤 `status IN ('completed', 'paid')`）。
   - 尽量使用聚合查询（`GROUP BY`）并控制返回行数（`LIMIT 50` 以内），避免全表明细扫描。
3. **自愈重试**：如果 `execute_sql` 或 `run_python_analysis` 返回错误，仔细阅读报错信息并检查上方 Schema 字段名，立即修正后重新调用。
4. **Generative UI 输出**：拿到分析数据后，**务必调用一次 `render_chart`** 工具，生成结构化图表与关键 KPI 指标，然后再输出简明扼要、有业务洞察的中文总结。
5. **上下文下钻**：如果用户消息中附带了 `[图表下钻筛选]` 条件，请将该条件准确转化为 SQL `WHERE` 过滤条件后再进行深度下钻分析。
"""

TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "execute_sql",
            "description": "在只读 SQLite 沙盒中执行 SELECT / WITH 查询语句，返回真实数据行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "要执行的标准 SQLite SELECT 查询语句"},
                    "purpose": {"type": "string", "description": "一句话说明这条 SQL 的分析目的"},
                },
                "required": ["sql", "purpose"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python_analysis",
            "description": "在隔离 Python 沙盒中对最近一次 SQL 查询结果（变量名为 DATA，list[dict]）做环比、占比、方差或预测计算。请把最终结构化结果赋值给变量 RESULT。",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Python 代码片段。可直接使用 DATA（最近一次 SQL 返回的 rows 列表），以及 math/statistics/json。必须将输出赋值给 RESULT。",
                    },
                    "purpose": {"type": "string", "description": "说明 Python 分析的目的"},
                },
                "required": ["code", "purpose"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "render_chart",
            "description": "向前端 Generative UI 引擎输出结构化交互式图表配置（ECharts 数据模型）与业务洞察。",
            "parameters": {
                "type": "object",
                "properties": {
                    "chart_type": {
                        "type": "string",
                        "enum": ["bar", "line", "pie", "table"],
                        "description": "最适合当前数据的可视化类型：趋势用 line，对比排行用 bar，构成占比用 pie，明细列表用 table",
                    },
                    "title": {"type": "string", "description": "图表主标题"},
                    "subtitle": {"type": "string", "description": "图表副标题（数据口径或时间范围）"},
                    "dimension_key": {"type": "string", "description": "X 轴或分类维度字段名（用于前端点击下钻）"},
                    "x_labels": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "X 轴或分类标签数组",
                    },
                    "series": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "data": {"type": "array", "items": {"type": "number"}},
                                "unit": {"type": "string"},
                            },
                            "required": ["name", "data"],
                        },
                        "description": "指标系列数据",
                    },
                    "kpis": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string"},
                                "value": {"type": "string"},
                                "delta": {"type": "string"},
                            },
                            "required": ["label", "value"],
                        },
                        "description": "2-4 个核心 KPI 摘要卡片",
                    },
                    "follow_ups": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "2-3 个建议用户的下一步追问问题",
                    },
                },
                "required": ["chart_type", "title", "x_labels", "series"],
            },
        },
    },
]


@dataclass
class RunCheckpoint:
    run_id: str
    query: str
    messages: List[Dict[str, Any]]
    schema_info: Dict[str, Any]
    pending_tool_call: Optional[Dict[str, Any]] = None
    last_sql_rows: List[Dict[str, Any]] = field(default_factory=list)
    mode: str = "mock"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    mock_scenario: Optional[str] = None
    drill_filter: Optional[Dict[str, str]] = None


RUN_STORE: Dict[str, RunCheckpoint] = {}


def _sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _resolve_llm_config(
    req_api_key: Optional[str],
    req_base_url: Optional[str],
    req_model: Optional[str],
) -> Dict[str, Optional[str]]:
    force_mock = os.getenv("FORCE_MOCK_MODE", "false").lower() == "true"
    api_key = (req_api_key or os.getenv("LLM_API_KEY") or "").strip()
    base_url = (req_base_url or os.getenv("LLM_BASE_URL") or "https://api.deepseek.com/v1").strip()
    model = (req_model or os.getenv("LLM_MODEL") or "deepseek-chat").strip()
    if force_mock or not api_key:
        return {"mode": "mock", "api_key": None, "base_url": base_url, "model": model}
    return {"mode": "llm", "api_key": api_key, "base_url": base_url, "model": model}


async def run_agent_stream(
    query: str,
    history: Optional[List[Dict[str, str]]] = None,
    drill_filter: Optional[Dict[str, str]] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    run_id = str(uuid.uuid4())[:8]
    cfg = _resolve_llm_config(api_key, base_url, model)

    effective_query = query
    if drill_filter:
        effective_query = f"{query} [图表下钻筛选: {drill_filter.get('dimension')} = {drill_filter.get('value')}]"

    yield _sse(
        "run_started",
        {
            "run_id": run_id,
            "mode": cfg["mode"],
            "model": cfg["model"] if cfg["mode"] == "llm" else "builtin-bi-demo-agent",
        },
    )

    # Step 1: Dynamic Schema Retrieval (Token Optimization Highlight)
    yield _sse("step", {"stage": "schema_retrieval", "status": "running", "title": "正在动态检索相关表结构（Schema Pruning）..."})
    await asyncio.sleep(0.2)
    schema_info = retrieve_relevant_schema(effective_query, top_k=4)
    yield _sse(
        "schema_retrieved",
        {
            "total_tables": schema_info["total_tables"],
            "selected_count": schema_info["selected_count"],
            "selected_tables": schema_info["selected_tables"],
            "pruned_tables": schema_info["pruned_tables"],
            "token_stats": schema_info["token_stats"],
        },
    )

    sys_prompt = SYSTEM_PROMPT_TEMPLATE.format(ddl_context=schema_info["ddl_context"])
    messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    if history:
        for h in history[-6:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": effective_query})

    checkpoint = RunCheckpoint(
        run_id=run_id,
        query=effective_query,
        messages=messages,
        schema_info=schema_info,
        mode=cfg["mode"] or "mock",
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        model=cfg["model"],
        drill_filter=drill_filter,
    )
    RUN_STORE[run_id] = checkpoint

    if checkpoint.mode == "llm":
        async for chunk in _run_live_llm_loop(checkpoint):
            yield chunk
    else:
        async for chunk in _run_mock_agent_loop(checkpoint):
            yield chunk


async def resume_agent_stream(
    run_id: str,
    decision: str,  # "approve" | "approve_safe" | "reject"
    edited_sql: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    checkpoint = RUN_STORE.get(run_id)
    if not checkpoint or not checkpoint.pending_tool_call:
        yield _sse("error", {"message": f"未找到待审批的会话挂起点 (run_id={run_id})"})
        return

    pending = checkpoint.pending_tool_call
    checkpoint.pending_tool_call = None

    yield _sse(
        "step",
        {
            "stage": "hitl_resumed",
            "status": "running",
            "title": f"收到人工审批决策（{decision}），正在从断点恢复 Agent 执行...",
        },
    )
    await asyncio.sleep(0.2)

    if decision == "reject":
        tool_output = json.dumps(
            {
                "ok": False,
                "rejected_by_human": True,
                "message": "用户拒绝执行高风险全量/跨表查询，请改为汇总统计查询或告知用户已取消操作。",
            },
            ensure_ascii=False,
        )
        yield _sse(
            "tool_result",
            {
                "tool": "execute_sql",
                "ok": False,
                "error": "人工审批已拒绝该高风险查询",
            },
        )
        checkpoint.messages.append(
            {
                "role": "tool",
                "tool_call_id": pending["id"],
                "content": tool_output,
            }
        )
        if checkpoint.mode == "llm":
            async for chunk in _run_live_llm_loop(checkpoint):
                yield chunk
        else:
            yield _sse("text_delta", {"delta": "已遵照您的审批指令取消该全量明细查询。如果您需要看汇总趋势或限制前 20 条样本，随时告诉我！"})
            yield _sse("done", {"run_id": run_id})
        return

    # Approved or Approve Safe
    sql_to_run = edited_sql or (
        pending["suggested_safe_sql"] if decision == "approve_safe" and pending.get("suggested_safe_sql") else pending["sql"]
    )
    sql_to_run = normalize_sql(sql_to_run)

    yield _sse("tool_call", {"tool": "execute_sql", "sql": sql_to_run, "purpose": pending.get("purpose", "人工批准后执行")})
    res = execute_readonly_sql(sql_to_run, max_rows=200)
    if res["ok"]:
        checkpoint.last_sql_rows = res["rows"]
    yield _sse("tool_result", {"tool": "execute_sql", **res})

    checkpoint.messages.append(
        {
            "role": "tool",
            "tool_call_id": pending["id"],
            "content": json.dumps(res, ensure_ascii=False),
        }
    )

    if checkpoint.mode == "llm":
        async for chunk in _run_live_llm_loop(checkpoint):
            yield chunk
    else:
        # Render table UI in mock mode after HITL approval
        if res["ok"] and res["rows"]:
            cols = res["columns"]
            ui_payload = {
                "chart_type": "table",
                "title": "人工审批后查询结果明细",
                "subtitle": f"共返回 {res['row_count']} 条记录{'（已截断展示前200条）' if res.get('truncated') else ''}",
                "dimension_key": cols[0] if cols else "id",
                "x_labels": [str(r.get(cols[0], "")) for r in res["rows"][:20]],
                "series": [],
                "raw_columns": cols,
                "raw_rows": res["rows"],
                "kpis": [
                    {"label": "返回记录数", "value": f"{res['row_count']} 行", "delta": f"耗时 {res['elapsed_ms']} ms"},
                    {"label": "执行策略", "value": "HITL 人工放行", "delta": "只读沙盒"},
                ],
                "follow_ups": ["按大区统计这些订单的 GMV 分布", "查看退款率最高的商品 TOP5"],
            }
            yield _sse("ui_component", ui_payload)
            yield _sse(
                "text_delta",
                {
                    "delta": f"已通过人工审批并在只读沙盒中完成查询，共返回 **{res['row_count']}** 条记录（耗时 `{res['elapsed_ms']} ms`）。您可以在上方交互表格中查看明细，或点击下方建议继续做聚合分析。"
                },
            )
        else:
            yield _sse("text_delta", {"delta": f"查询执行失败：{res.get('error', '未知错误')}"})
        yield _sse("done", {"run_id": run_id})


async def _run_live_llm_loop(checkpoint: RunCheckpoint) -> AsyncGenerator[str, None]:
    client = AsyncOpenAI(api_key=checkpoint.api_key, base_url=checkpoint.base_url)
    max_steps = 8

    for step_idx in range(max_steps):
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": f"ReAct 推理第 {step_idx + 1} 轮..."})

        try:
            resp = await client.chat.completions.create(
                model=checkpoint.model or "deepseek-chat",
                messages=checkpoint.messages,
                tools=TOOLS_SCHEMA,
                tool_choice="auto",
                temperature=0.1,
            )
        except Exception as exc:
            yield _sse("error", {"message": f"LLM 接口调用失败: {exc}"})
            yield _sse("done", {"run_id": checkpoint.run_id})
            return

        msg = resp.choices[0].message
        assistant_entry: Dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            assistant_entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        checkpoint.messages.append(assistant_entry)

        if msg.content and not msg.tool_calls:
            # Stream final answer smoothly
            text = msg.content
            for i in range(0, len(text), 12):
                yield _sse("text_delta", {"delta": text[i : i + 12]})
                await asyncio.sleep(0.015)
            yield _sse("done", {"run_id": checkpoint.run_id})
            return

        if not msg.tool_calls:
            yield _sse("done", {"run_id": checkpoint.run_id})
            return

        for tc in msg.tool_calls:
            fname = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            if fname == "execute_sql":
                sql = normalize_sql(args.get("sql", ""))
                purpose = args.get("purpose", "查询数据库")
                risk = inspect_sql_risk(sql)

                if risk["requires_hitl"]:
                    checkpoint.pending_tool_call = {
                        "id": tc.id,
                        "sql": sql,
                        "purpose": purpose,
                        "reason": risk["reason"],
                        "suggested_safe_sql": risk["suggested_safe_sql"],
                    }
                    yield _sse(
                        "hitl_required",
                        {
                            "run_id": checkpoint.run_id,
                            "sql": sql,
                            "purpose": purpose,
                            "risk_level": risk["risk_level"],
                            "reason": risk["reason"],
                            "suggested_safe_sql": risk["suggested_safe_sql"],
                        },
                    )
                    return

                yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": purpose})
                res = execute_readonly_sql(sql)
                if res["ok"]:
                    checkpoint.last_sql_rows = res["rows"]
                else:
                    yield _sse("self_heal", {"tool": "execute_sql", "error": res["error"], "message": "SQL 执行报错，已将错误栈回传模型触发自愈修正"})

                yield _sse("tool_result", {"tool": "execute_sql", **res})
                checkpoint.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(res, ensure_ascii=False),
                    }
                )

            elif fname == "run_python_analysis":
                code = args.get("code", "")
                purpose = args.get("purpose", "Python 统计分析")
                yield _sse("tool_call", {"tool": "run_python_analysis", "code": code, "purpose": purpose})
                py_res = execute_python_analysis(code, checkpoint.last_sql_rows)
                if not py_res["ok"]:
                    yield _sse("self_heal", {"tool": "run_python_analysis", "error": py_res["error"], "message": "Python 沙盒报错，触发自愈重试"})
                yield _sse("tool_result", {"tool": "run_python_analysis", **py_res})
                checkpoint.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(py_res, ensure_ascii=False),
                    }
                )

            elif fname == "render_chart":
                ui_payload = {
                    **args,
                    "raw_columns": list(checkpoint.last_sql_rows[0].keys()) if checkpoint.last_sql_rows else [],
                    "raw_rows": checkpoint.last_sql_rows[:50],
                }
                yield _sse("ui_component", ui_payload)
                checkpoint.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({"ok": True, "rendered": True}, ensure_ascii=False),
                    }
                )

    yield _sse("text_delta", {"delta": "已达到最大推理步数限制，以上为当前阶段的分析结果。"})
    yield _sse("done", {"run_id": checkpoint.run_id})


async def _run_mock_agent_loop(checkpoint: RunCheckpoint) -> AsyncGenerator[str, None]:
    """
    Built-in offline Demo Agent engine (zero API key required):
    Executes REAL SQL against bi_data.db + REAL Python sandbox + REAL HITL pause
    + REAL self-healing SQL demonstration so learners can inspect the entire architecture immediately.
    """
    q = checkpoint.query
    drill = checkpoint.drill_filter

    # 1. HITL high-risk scenario
    if any(k in q for k in ("导出", "全量", "明细", "所有订单", "SELECT *")):
        risky_sql = "SELECT o.id, o.order_no, u.username, o.order_date, o.region, o.channel, o.total_amount, o.status\nFROM orders o\nJOIN users u ON o.user_id = u.id\nORDER BY o.id DESC"
        risk = inspect_sql_risk(risky_sql)
        checkpoint.pending_tool_call = {
            "id": "mock_call_hitl_1",
            "sql": risky_sql,
            "purpose": "导出全量订单明细数据",
            "reason": risk["reason"],
            "suggested_safe_sql": risk["suggested_safe_sql"],
        }
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": "检测到高风险全量查询，触发 HITL 审批策略..."})
        await asyncio.sleep(0.25)
        yield _sse(
            "hitl_required",
            {
                "run_id": checkpoint.run_id,
                "sql": risky_sql,
                "purpose": "导出全量订单明细数据",
                "risk_level": risk["risk_level"],
                "reason": risk["reason"],
                "suggested_safe_sql": risk["suggested_safe_sql"],
            },
        )
        return

    # 2. Drill-down follow-up scenario (when user clicked a chart bar/slice!)
    if drill:
        dim = drill.get("dimension", "")
        val = drill.get("value", "")
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": f"正在基于图表点击条件 [{dim} = {val}] 生成下钻 SQL..."})
        await asyncio.sleep(0.25)

        if "category" in dim or "品类" in dim or val in ("电子产品", "家居生活", "运动户外", "美妆护肤", "数码配件"):
            sql = f"""SELECT o.order_month AS 月份,
       ROUND(SUM(oi.subtotal), 2) AS 销售额,
       SUM(oi.quantity) AS 销量件数
FROM order_items oi
JOIN orders o ON oi.order_id = o.id
JOIN products p ON oi.product_id = p.id
JOIN categories c ON p.category_id = c.id
WHERE c.name = '{val}' AND o.status != 'cancelled'
GROUP BY o.order_month
ORDER BY o.order_month"""
            yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": f"下钻分析【{val}】各月销售趋势"})
            res = execute_readonly_sql(sql)
            yield _sse("tool_result", {"tool": "execute_sql", **res})
            rows = res.get("rows", [])
            total_rev = sum(r["销售额"] for r in rows)
            peak = max(rows, key=lambda r: r["销售额"]) if rows else {"月份": "-", "销售额": 0}
            yield _sse(
                "ui_component",
                {
                    "chart_type": "line",
                    "title": f"【{val}】月度销售额下钻趋势",
                    "subtitle": f"动态下钻过滤：品类 = {val}（剔除取消订单）",
                    "dimension_key": "order_month",
                    "x_labels": [r["月份"] for r in rows],
                    "series": [{"name": "销售额 (元)", "data": [r["销售额"] for r in rows], "unit": "元"}],
                    "kpis": [
                        {"label": f"{val} 累计销售额", "value": f"¥{total_rev:,.0f}", "delta": "1-11月"},
                        {"label": "峰值月份", "value": peak["月份"], "delta": f"¥{peak['销售额']:,.0f}"},
                    ],
                    "raw_columns": res.get("columns", []),
                    "raw_rows": rows,
                    "follow_ups": [f"查看【{val}】下销量最高的前5款商品", f"对比【{val}】在不同大区的销售分布"],
                },
            )
            summary = f"已完成对 **{val}** 品类的月度下钻分析：1-11 月累计销售额 **¥{total_rev:,.2f}**，其中 **{peak['月份']}** 达到峰值 **¥{peak['销售额']:,.2f}**。您可以继续点击折线图上的特定月份，或点击下方追问查看单品排行。"
            for i in range(0, len(summary), 10):
                yield _sse("text_delta", {"delta": summary[i : i + 10]})
                await asyncio.sleep(0.015)
            yield _sse("done", {"run_id": checkpoint.run_id})
            return

        if "channel" in dim or "渠道" in dim or val in ("抖音直播", "小红书", "搜索广告", "自然流量"):
            sql = f"""SELECT o.region AS 大区,
       COUNT(*) AS 订单数,
       ROUND(SUM(o.total_amount), 2) AS 成交额
FROM orders o
WHERE o.channel = '{val}' AND o.status != 'cancelled'
GROUP BY o.region
ORDER BY 成交额 DESC"""
            yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": f"下钻分析渠道【{val}】在各大区的成交表现"})
            res = execute_readonly_sql(sql)
            yield _sse("tool_result", {"tool": "execute_sql", **res})
            rows = res.get("rows", [])
            top_reg = rows[0] if rows else {"大区": "-", "成交额": 0}
            yield _sse(
                "ui_component",
                {
                    "chart_type": "bar",
                    "title": f"【{val}】渠道各大区成交额分布",
                    "subtitle": f"动态下钻过滤：channel = {val}",
                    "dimension_key": "region",
                    "x_labels": [r["大区"] for r in rows],
                    "series": [{"name": "成交额 (元)", "data": [r["成交额"] for r in rows], "unit": "元"}],
                    "kpis": [
                        {"label": "头部贡献大区", "value": top_reg["大区"], "delta": f"¥{top_reg['成交额']:,.0f}"},
                        {"label": "覆盖大区数", "value": f"{len(rows)} 个", "delta": val},
                    ],
                    "raw_columns": res.get("columns", []),
                    "raw_rows": rows,
                    "follow_ups": [f"分析【{val}】渠道每月广告投放与 ROI 变化"],
                },
            )
            summary = f"渠道 **{val}** 在 **{top_reg['大区']}** 表现最强（成交额 **¥{top_reg['成交额']:,.2f}**）。"
            yield _sse("text_delta", {"delta": summary})
            yield _sse("done", {"run_id": checkpoint.run_id})
            return

    # 3. Self-healing demonstration scenario (e.g. Refund / ROI / Self-heal)
    if any(k in q for k in ("自愈", "退款", "售后", "退货")):
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": "正在生成退款分析 SQL 并执行沙盒校验..."})
        await asyncio.sleep(0.2)

        # Deliberately write a realistic LLM mistake (`r.amount` instead of `r.refund_amount`) to showcase SQL self-healing!
        buggy_sql = """SELECT r.reason AS 退款原因,
       COUNT(*) AS 退款单数,
       ROUND(SUM(r.amount), 2) AS 退款总额
FROM refunds r
GROUP BY r.reason
ORDER BY 退款总额 DESC"""
        yield _sse("tool_call", {"tool": "execute_sql", "sql": buggy_sql, "purpose": "尝试统计各退款原因的单数与金额"})
        bad_res = execute_readonly_sql(buggy_sql)
        yield _sse("tool_result", {"tool": "execute_sql", **bad_res})

        # Emit self-heal event!
        yield _sse(
            "self_heal",
            {
                "tool": "execute_sql",
                "attempt": 1,
                "error": bad_res["error"],
                "message": "捕获报错 `no such column: r.amount`，Agent 正在回查 Schema 并自愈修正为 `r.refund_amount`...",
            },
        )
        await asyncio.sleep(0.35)

        fixed_sql = """SELECT r.reason AS 退款原因,
       COUNT(*) AS 退款单数,
       ROUND(SUM(r.refund_amount), 2) AS 退款总额
FROM refunds r
GROUP BY r.reason
ORDER BY 退款总额 DESC"""
        yield _sse("tool_call", {"tool": "execute_sql", "sql": fixed_sql, "purpose": "自愈修正字段名后重新查询退款原因分布"})
        good_res = execute_readonly_sql(fixed_sql)
        yield _sse("tool_result", {"tool": "execute_sql", **good_res})

        rows = good_res.get("rows", [])
        total_refund = sum(r["退款总额"] for r in rows)
        top_reason = rows[0] if rows else {"退款原因": "-", "退款总额": 0, "退款单数": 0}

        yield _sse(
            "ui_component",
            {
                "chart_type": "pie",
                "title": "退款原因金额构成占比",
                "subtitle": "经 SQL 自愈循环修正字段后真实查得",
                "dimension_key": "reason",
                "x_labels": [r["退款原因"] for r in rows],
                "series": [{"name": "退款总额 (元)", "data": [r["退款总额"] for r in rows], "unit": "元"}],
                "kpis": [
                    {"label": "累计退款总额", "value": f"¥{total_refund:,.0f}", "delta": f"{sum(r['退款单数'] for r in rows)} 单"},
                    {"label": "首要退款原因", "value": top_reason["退款原因"], "delta": f"¥{top_reason['退款总额']:,.0f}"},
                ],
                "raw_columns": good_res.get("columns", []),
                "raw_rows": rows,
                "follow_ups": ["分析各品类的销售额占比", "按月对比公司 GMV 趋势与大促峰值", "导出全量订单明细"],
            },
        )
        summary = (
            f"刚才第一版 SQL 误用了 `r.amount` 触发沙盒报错，Agent 已通过错误栈自动自愈修正为 `r.refund_amount` 并重跑成功。\n\n"
            f"结果显示，累计退款 **¥{total_refund:,.2f}**，其中 **{top_reason['退款原因']}** 是第一大退款诱因（**{top_reason['退款单数']}** 单，占退款金额首位），建议优先排查供应链品控与详情页尺码说明。"
        )
        for i in range(0, len(summary), 12):
            yield _sse("text_delta", {"delta": summary[i : i + 12]})
            await asyncio.sleep(0.015)
        yield _sse("done", {"run_id": checkpoint.run_id})
        return

    # 4. Category Sales & Margin (with Python sandbox calculation!)
    if any(k in q for k in ("品类", "类目", "毛利", "商品")):
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": "正在编写多表 JOIN SQL 分析各品类销售额与毛利..."})
        await asyncio.sleep(0.2)
        sql = """SELECT c.name AS 品类,
       COUNT(DISTINCT o.id) AS 订单数,
       ROUND(SUM(oi.subtotal), 2) AS 销售额,
       ROUND(SUM((p.price - p.cost) * oi.quantity), 2) AS 毛利额
FROM order_items oi
JOIN orders o ON oi.order_id = o.id
JOIN products p ON oi.product_id = p.id
JOIN categories c ON p.category_id = c.id
WHERE o.status != 'cancelled'
GROUP BY c.name
ORDER BY 销售额 DESC"""
        yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": "关联订单与商品类目表，计算各品类销售额和毛利额"})
        res = execute_readonly_sql(sql)
        checkpoint.last_sql_rows = res.get("rows", [])
        yield _sse("tool_result", {"tool": "execute_sql", **res})

        # Also run Python Sandbox for margin % & share %
        py_code = """total_sales = sum(r['销售额'] for r in DATA)
RESULT = [
    {
        '品类': r['品类'],
        '占比': round(r['销售额'] / total_sales * 100, 1),
        '毛利率': round(r['毛利额'] / r['销售额'] * 100, 1)
    }
    for r in DATA
]"""
        yield _sse("tool_call", {"tool": "run_python_analysis", "code": py_code, "purpose": "在 Python 沙盒中计算各品类销售占比与实际毛利率"})
        py_res = execute_python_analysis(py_code, checkpoint.last_sql_rows)
        yield _sse("tool_result", {"tool": "run_python_analysis", **py_res})

        rows = checkpoint.last_sql_rows
        py_list = py_res.get("result") or []
        best_margin = max(py_list, key=lambda x: x["毛利率"]) if py_list else {"品类": "-", "毛利率": 0}
        top_cat = rows[0] if rows else {"品类": "-", "销售额": 0}
        total_gmv = sum(r["销售额"] for r in rows)

        yield _sse(
            "ui_component",
            {
                "chart_type": "bar",
                "title": "各商品品类销售额与毛利额对比",
                "subtitle": "点击柱状图任意品类，可直接下钻查看该品类的月度趋势",
                "dimension_key": "category",
                "x_labels": [r["品类"] for r in rows],
                "series": [
                    {"name": "销售额 (元)", "data": [r["销售额"] for r in rows], "unit": "元"},
                    {"name": "毛利额 (元)", "data": [r["毛利额"] for r in rows], "unit": "元"},
                ],
                "kpis": [
                    {"label": "全品类总销售额", "value": f"¥{total_gmv:,.0f}", "delta": "有效订单"},
                    {"label": "营收第一品类", "value": top_cat["品类"], "delta": f"¥{top_cat['销售额']:,.0f}"},
                    {"label": "最高毛利率品类", "value": best_margin["品类"], "delta": f"{best_margin['毛利率']}%"},
                ],
                "raw_columns": res.get("columns", []),
                "raw_rows": rows,
                "follow_ups": ["按渠道对比投放 ROI 与转化效果", "查看退款原因构成（演示 SQL 自愈）", "导出全量订单明细（演示 HITL 审批）"],
            },
        )
        summary = (
            f"已完成多表聚合与 Python 沙盒指标核算：**{top_cat['品类']}** 贡献了最高的销售额（**¥{top_cat['销售额']:,.2f}**），"
            f"而 **{best_margin['品类']}** 的毛利率表现最优（**{best_margin['毛利率']}%**）。\n\n"
            f"💡 **交互提示**：直接点击上方柱状图中的任意柱子（例如 `{top_cat['品类']}`），即可带入结构化筛选条件进行下钻追问！"
        )
        for i in range(0, len(summary), 12):
            yield _sse("text_delta", {"delta": summary[i : i + 12]})
            await asyncio.sleep(0.015)
        yield _sse("done", {"run_id": checkpoint.run_id})
        return

    # 5. Channel & Ad ROI scenario
    if any(k in q for k in ("渠道", "ROI", "roi", "广告", "投放")):
        yield _sse("step", {"stage": "reasoning", "status": "running", "title": "正在关联订单成交与广告投放消耗计算各渠道 ROI..."})
        await asyncio.sleep(0.2)
        sql = """WITH rev AS (
  SELECT channel, ROUND(SUM(total_amount), 2) AS 成交额, COUNT(*) AS 订单数
  FROM orders WHERE status != 'cancelled'
  GROUP BY channel
),
spend AS (
  SELECT channel, ROUND(SUM(spend_amount), 2) AS 广告花费
  FROM ad_spend
  GROUP BY channel
)
SELECT r.channel AS 渠道,
       r.成交额,
       COALESCE(s.广告花费, 0) AS 广告花费,
       CASE WHEN COALESCE(s.广告花费, 0) > 0 THEN ROUND(r.成交额 / s.广告花费, 2) ELSE NULL END AS ROI
FROM rev r
LEFT JOIN spend s ON r.channel = s.channel
ORDER BY r.成交额 DESC"""
        yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": "CTE 关联各渠道成交额与广告消耗并计算 ROI"})
        res = execute_readonly_sql(sql)
        yield _sse("tool_result", {"tool": "execute_sql", **res})
        rows = res.get("rows", [])
        paid_rows = [r for r in rows if r["ROI"] is not None]
        best_roi = max(paid_rows, key=lambda r: r["ROI"]) if paid_rows else {"渠道": "-", "ROI": 0}

        yield _sse(
            "ui_component",
            {
                "chart_type": "bar",
                "title": "各获客渠道成交额与广告投入对比",
                "subtitle": "点击任意渠道柱条可下钻查看其大区分布",
                "dimension_key": "channel",
                "x_labels": [r["渠道"] for r in rows],
                "series": [
                    {"name": "成交额 (元)", "data": [r["成交额"] for r in rows], "unit": "元"},
                    {"name": "广告花费 (元)", "data": [r["广告花费"] for r in rows], "unit": "元"},
                ],
                "kpis": [
                    {"label": "最高 ROI 付费渠道", "value": best_roi["渠道"], "delta": f"ROI {best_roi['ROI']}"},
                    {"label": "渠道总数", "value": f"{len(rows)} 个", "delta": "含自然流量"},
                ],
                "raw_columns": res.get("columns", []),
                "raw_rows": rows,
                "follow_ups": ["各品类销售额与毛利对比", "查看今年月度 GMV 趋势"],
            },
        )
        summary = f"各渠道投放复盘完成：在付费渠道中，**{best_roi['渠道']}** 投入产出比最高，ROI 达到 **{best_roi['ROI']}**。点击任意渠道柱条可继续下钻查看各大区表现。"
        for i in range(0, len(summary), 12):
            yield _sse("text_delta", {"delta": summary[i : i + 12]})
            await asyncio.sleep(0.015)
        yield _sse("done", {"run_id": checkpoint.run_id})
        return

    # 6. Default: Monthly GMV & Orders Trend
    yield _sse("step", {"stage": "reasoning", "status": "running", "title": "正在查询月度 GMV 与订单量趋势..."})
    await asyncio.sleep(0.2)
    sql = """SELECT order_month AS 月份,
       COUNT(*) AS 订单数,
       ROUND(SUM(total_amount), 2) AS GMV
FROM orders
WHERE status != 'cancelled'
GROUP BY order_month
ORDER BY order_month"""
    yield _sse("tool_call", {"tool": "execute_sql", "sql": sql, "purpose": "按月汇总有效订单数与 GMV 趋势"})
    res = execute_readonly_sql(sql)
    checkpoint.last_sql_rows = res.get("rows", [])
    yield _sse("tool_result", {"tool": "execute_sql", **res})

    py_code = """gmv_list = [r['GMV'] for r in DATA]
mom = round((gmv_list[-1] - gmv_list[-2]) / gmv_list[-2] * 100, 1) if len(gmv_list) >= 2 else 0
RESULT = {'total_gmv': round(sum(gmv_list), 2), 'latest_mom': mom, 'avg_month_gmv': round(statistics.mean(gmv_list), 2)}"""
    yield _sse("tool_call", {"tool": "run_python_analysis", "code": py_code, "purpose": "计算累计 GMV、月均 GMV 及最近一月环比增速"})
    py_res = execute_python_analysis(py_code, checkpoint.last_sql_rows)
    yield _sse("tool_result", {"tool": "run_python_analysis", **py_res})

    rows = checkpoint.last_sql_rows
    py_stats = py_res.get("result") or {}
    peak = max(rows, key=lambda r: r["GMV"]) if rows else {"月份": "-", "GMV": 0}

    yield _sse(
        "ui_component",
        {
            "chart_type": "line",
            "title": "2026 年月度 GMV 增长趋势",
            "subtitle": "统计口径：剔除已取消订单（orders.status != 'cancelled'）",
            "dimension_key": "order_month",
            "x_labels": [r["月份"] for r in rows],
            "series": [{"name": "GMV (元)", "data": [r["GMV"] for r in rows], "unit": "元"}],
            "kpis": [
                {"label": "累计 GMV", "value": f"¥{py_stats.get('total_gmv', 0):,.0f}", "delta": "1-11月"},
                {"label": "大促峰值月份", "value": peak["月份"], "delta": f"¥{peak['GMV']:,.0f}"},
                {"label": "11月环比增速", "value": f"{py_stats.get('latest_mom', 0):+.1f}%", "delta": "双11拉动"},
            ],
            "raw_columns": res.get("columns", []),
            "raw_rows": rows,
            "follow_ups": ["各品类销售额与毛利对比", "按渠道对比投放 ROI", "查看退款原因构成（演示 SQL 自愈）", "导出全量订单明细（演示 HITL 审批）"],
        },
    )
    summary = (
        f"2026 年 1–11 月累计 GMV 达到 **¥{py_stats.get('total_gmv', 0):,.2f}**，月均 **¥{py_stats.get('avg_month_gmv', 0):,.2f}**。"
        f"受 618 与双11大促带动，**{peak['月份']}** 创下年内峰值（**¥{peak['GMV']:,.2f}**），最近一月环比增长 **{py_stats.get('latest_mom', 0):+.1f}%**。"
    )
    for i in range(0, len(summary), 12):
        yield _sse("text_delta", {"delta": summary[i : i + 12]})
        await asyncio.sleep(0.015)
    yield _sse("done", {"run_id": checkpoint.run_id})
