# 03｜HITL 人工审批与断点续跑机制

> **阅读目标**：搞懂企业级 Agent 中最被面试官看重的工程设计之一——**Human-in-the-Loop（人在回路）**，以及无状态 HTTP 请求之间如何“暂停并从断点恢复”。

---

## 1. 为什么一定要有 HITL（人在回路）？

你可能会想：“我已经在 System Prompt 里写了 `禁止导出全量数据`，还不够吗？”

**不够。** Prompt 只是软约束，大模型依然可能因为用户诱导、理解偏差写出一条没有 `LIMIT` 的全表大查询，或者关联 4 张百万级大表把生产库拖垮。

因此工业界的标准做法是：**把高风险动作的拦截权限收归确定性代码（风控引擎），在执行前强制挂起，让人类拍板后再继续。**

---

## 2. 本项目触发 HITL 的两条红线

打开 [`backend/sandbox.py`](../backend/sandbox.py) 第 75–105 行，看 `inspect_sql_risk()` 的静态规则：

| 规则 | 识别条件 | 风险原因 | 系统同时给出的贴心降级方案 |
|---|---|---|---|
| **规则 1：全量明细扫描** | 出现 `SELECT *` 且无聚合函数，且无 `LIMIT`（或 `LIMIT > 100`）；或者无聚合且完全没有 `LIMIT` | 可能造成敏感明细全量导出或大结果集内存溢出 | 自动生成 `suggested_safe_sql`（追加或改写为 `LIMIT 50`） |
| **规则 2：无条件多表 Cross Join** | SQL 中包含 `>= 2` 个 `JOIN`（跨 3 张以上表），且没有 `WHERE` 过滤和合理 `LIMIT` | 笛卡尔积或大表全扫描计算开销极高 | 建议追加 `LIMIT 50` 或人工确认后放行 |

> 💡 **思考**：在左侧快捷按钮点击「**导出全量订单明细**」时，Agent 会生成一条不带 `LIMIT` 的 `SELECT o.id, ... FROM orders o JOIN users u ...` 查询，精准命中规则 1！

---

## 3. 挂起与恢复的完整状态流转

HTTP 请求本身是短连接，SSE 流一旦在挂起时中断，后端怎么知道刚才聊到哪一步了？
答案是：**Checkpoint（检查点存储）**。

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户
    participant FE as React 前端
    participant API as FastAPI
    participant Store as RUN_STORE (检查点仓库)
    participant Agent as Agent 引擎

    User->>FE: 发送“导出全量订单明细数据”
    FE->>API: POST /api/chat
    API->>Agent: 生成 run_id (例如 "a1b2c3d4")
    Agent->>Store: 保存 RunCheckpoint (messages, schema_info, mode)
    Agent->>Agent: inspect_sql_risk(sql) -> requires_hitl = True
    Agent->>Store: 写入 pending_tool_call (含 tool_call_id, sql, suggested_safe_sql)
    Agent-->>FE: 推送 event: hitl_required { run_id, sql, reason, suggested_safe_sql }
    Note over Agent,FE: 此时 return 结束本次 SSE 流，Agent 处于“休眠挂起态”

    FE-->>User: 渲染 HitlApprovalCard 审批卡片（3 个决策按钮）
    User->>FE: 点击“安全放行 (自动加 LIMIT 50)”
    FE->>API: POST /api/chat/resume { run_id: "a1b2c3d4", decision: "approve_safe" }
    API->>Store: 取出 RunCheckpoint 并消费 pending_tool_call
    
    alt decision == "approve_safe"
        API->>API: 使用 suggested_safe_sql 执行只读 SQL
    else decision == "approve"
        API->>API: 原样执行 pending.sql
    else decision == "reject"
        API->>Store: 构造 rejected_by_human 工具结果喂回 messages
    end

    API-->>FE: 推送 tool_call -> tool_result -> ui_component -> text_delta -> done
    FE-->>User: 在同一条消息气泡内继续渲染结果表格！
```

---

## 4. 代码细节拆解（前后端如何对齐）

### 后端检查点数据结构（`backend/agent.py` 第 127–142 行）
```python
@dataclass
class RunCheckpoint:
    run_id: str
    query: str
    messages: List[Dict[str, Any]]          # 完整的对话上下文（包含 system/user/assistant/tool）
    schema_info: Dict[str, Any]             # 本次裁剪后的表结构信息
    pending_tool_call: Optional[Dict[str, Any]] = None  # 被挂起的那个工具调用
    last_sql_rows: List[Dict[str, Any]] = field(default_factory=list)
    mode: str = "mock"                      # 记住当时是 mock 还是 live LLM
    ...
```

> **前端工程师特别注意**：在 OpenAI 的消息规范里，只要模型上一步发出了 `tool_calls`（带着 `tc.id`），下一步**必须**有一条 `role: "tool"` 且 `tool_call_id == tc.id` 的消息跟在后面，模型 API 才不会报格式错误！
> 所以无论用户点“放行”还是“拒绝”，`resume_agent_stream()`（第 231 行）都会严格补上一条带 `pending["id"]` 的 `tool` 消息，然后无缝接回 `_run_live_llm_loop(checkpoint)` 继续循环。

### 前端审批卡片（`frontend/src/components/HitlApprovalCard.tsx`）
- 收到 `hitl_required` 事件后，`useAgentStream.ts` 会把当前消息的 `isStreaming` 设为 `false`，并在消息对象上挂载 `hitl` 字段。
- 卡片展示风控原因 + 待执行 SQL 预览，并把用户的点击动作通过 `resumeHitl(msg.id, runId, decision)` 发往 `/api/chat/resume`。
- 拿到新 SSE 流后，**继续往同一个 `assistantId` 消息里追加 `traces`、`uiComponents` 和 `content`**，用户体验上就像对话从未中断过一样丝滑！

---

## 5. 面试加分思考：生产环境还要改哪里？

目前项目为了零依赖开箱即用，`RUN_STORE` 是一个内存字典（`Dict[str, RunCheckpoint]`）。
如果面试官问：**“线上多实例部署或者服务重启了，挂起的审批怎么办？”**
你可以直接回答：
> “Demo 里为了轻量存在内存里，线上只需要把 `RUN_STORE` 换成 **Redis（设置 TTL）或 PostgreSQL/SQLite 持久化表**，序列化 `messages` 和 `pending_tool_call`；如果是 LangGraph 框架，对应的就是它的 `Checkpointer + interrupt_before` 机制，原理完全相通。”

---

👉 **下一章**：[04｜前端流式通信与 Generative UI](./04-前端流式通信与Generative-UI.md)
