# 04｜前端流式通信与 Generative UI

> **阅读目标**：这是**前端工程师最亮眼的加分项**！掌握如何用 `fetch + ReadableStream` 解析复杂 SSE 协议，以及如何实现“后端吐结构化 UI + 前端可交互图表下钻”。

---

## 1. 为什么不用浏览器原生的 `EventSource`？

在前端面试里，做 AI 应用几乎必问这题。本项目 [`useAgentStream.ts`](../frontend/src/hooks/useAgentStream.ts) 选择了 **`fetch` + `ReadableStream` + `TextDecoder`**，原因有 3 个：

1. **`EventSource` 只支持 `GET` 请求**：我们每次提问需要通过请求体传 `query`、多轮 `history`、`drill_filter` 以及可选的 `llm_config`（包含敏感的 API Key，绝不能放在 URL Query 里！）。
2. **`EventSource` 无法自定义请求头**，也不方便用 `AbortController` 精准取消流。
3. **控制权更强**：需要自己处理网络分包（一个 TCP chunk 可能只传了半行 JSON，或者一次传了 3 个事件）。

### 手写 SSE 拆包原理（`useAgentStream.ts` 第 178–198 行）

SSE 协议规定每条消息以两个换行符 `\n\n` 结束：
```text
event: tool_call\n
data: {"tool":"execute_sql","sql":"SELECT ..."}\n\n
```

但网络读取 `reader.read()` 返回的二进制块是任意截断的！处理秘诀是维护一个**行缓冲区 `buffer`**：

```text
Chunk 1: "event: text_delta\ndata: {\"delta\":\"今年"       ──▶ 不含 "\n\n"，留在 buffer 等下一包
Chunk 2: "累计GMV\"}\n\nevent: done\ndata: {\"run_id\":\"1\"}\n\n"
   │
   ▼ 拼接后按 "\n\n" split：
   ├─ 完整帧 1: event: text_delta  -> 立即 dispatchEvent 渲染
   ├─ 完整帧 2: event: done        -> 立即关闭 loading 状态
   └─ frames.pop() 剩余未完结尾巴   -> 留回 buffer 等下一包
```

同时注意：`new TextDecoder('utf-8')` 在 `decode(value, { stream: true })` 时必须传 `stream: true`，防止一个中文 UTF-8 多字节字符刚好被网络包劈成两半导致乱码！

---

## 2. 本项目的 10 种 SSE 事件协议

前端状态机就是围绕后端推送的这 10 种事件运转的：

| 事件名 (`event:`) | 触发时机 | 前端对应操作 |
|---|---|---|
| `run_started` | 请求刚进入 Agent | 记录 `run_id` 与运行模式（`mock` / `llm`） |
| `step` | 切换推理阶段 | 更新顶部动态状态文案（如“ReAct 推理第 2 轮...”） |
| `schema_retrieved` | Schema 检索完成 | 展示“裁剪 X/15 张表 · 省 Y% Token”绿色徽章与明细 |
| `tool_call` | Agent 准备调用 SQL/Python | 在执行链路面板新增一条 `running` 状态的步骤卡片 |
| `tool_result` | 沙盒返回执行结果 | 回填耗时 `ms`、返回行数或错误提示 |
| `self_heal` | 工具执行报错触发重试 | 将对应步骤标为琥珀色 `已自愈修正`，提示正在自动修复 |
| `hitl_required` | 命中高风险 SQL 规则 | 暂停流，渲染 `HitlApprovalCard` 等待用户拍板 |
| `ui_component` | 模型调用了 `render_chart` | **核心！** 向消息追加一个可交互的 ECharts/表格渲染块 |
| `text_delta` | 输出业务洞察总结 | 逐段追加文字（打字机流式效果） |
| `done` / `error` | 推理结束或异常 | 关闭 `isStreaming` 加载状态 |

---

## 3. Generative UI：不只是输出 Markdown 表格

传统 Chatbot 的回答是“大段文字 + 静态 Markdown 表格”；而 **Generative UI（生成式界面）** 的核心思想是：
**让后端 Agent 通过工具调用吐出“UI 描述协议（JSON Spec）”，前端根据协议动态装配出可交互的富组件。**

看看 [`agent.py`](../backend/agent.py) 中 `render_chart` 工具的 JSON 契约（对应前端 [`UiComponentSpec`](../frontend/src/types/agent.ts)）：

```json
{
  "chart_type": "bar",
  "title": "各商品品类销售额与毛利额对比",
  "subtitle": "点击柱状图任意品类，可直接下钻查看该品类的月度趋势",
  "dimension_key": "category",
  "x_labels": ["电子产品", "家居生活", "运动户外", "美妆护肤", "数码配件"],
  "series": [
    { "name": "销售额 (元)", "data": [452100, 312000, ...] },
    { "name": "毛利额 (元)", "data": [168000, 145000, ...] }
  ],
  "kpis": [
    { "label": "全品类总销售额", "value": "¥1,280,500", "delta": "有效订单" }
  ],
  "follow_ups": ["按渠道对比投放 ROI 与转化效果", "..."]
}
```

### 前端组件如何消化这份协议？（`GenerativeChart.tsx`）
1. **顶部 KPI 卡片区**：自动把 `spec.kpis` 渲染成网格数据指标卡。
2. **多模态视图切换**：内置 `图表 / 数据` 双模式切换开关，既能看 ECharts（`bar` / `line` / `pie`），也能一键切回原始数据表格核对精确数字。
3. **推荐追问胶囊**：把 `spec.follow_ups` 渲染成可点击按钮，降低用户提问门槛。

---

## 4. 绝杀交互体验：点击图表直接下钻追问（Drill-Down）

普通图表只能“看”，而我们的图表能“点着继续问”！实现链路非常精巧：

```mermaid
flowchart LR
    A["1. 后端在 render_chart 指定<br/>dimension_key: 'category'"] --> B["2. 前端 ECharts 绑定点击事件<br/>chart.on('click', params => ...)"]
    B --> C["3. 捕获点击项<br/>{ dimension: 'category', value: '电子产品' }"]
    C --> D["4. 输入框上方弹出筛选胶囊<br/>并预填追问话术"]
    D --> E["5. 发送请求携带 drill_filter"]
    E --> F["6. 后端将筛选条件注入上下文<br/>生成带 WHERE c.name = '电子产品' 的下钻 SQL"]
```

核心代码在 [`GenerativeChart.tsx`](../frontend/src/components/GenerativeChart.tsx) 第 109–117 行：
```ts
const handleClick = (params: echarts.ECElementEvent) => {
  if (params.name) {
    onDrillSelect({
      dimension: spec.dimension_key || 'dimension',
      value: String(params.name),
    })
  }
}
chart.on('click', handleClick)
```
点击柱条后，[`App.tsx`](../frontend/src/App.tsx) 里的 `drillFilter` 状态被点亮，输入框上方立刻出现蓝色筛选条。这就是面试时最直观可演示的 **“AI + BI 双向状态联动”**。

---

👉 **下一章**：[05｜评测体系与面试实战指南](./05-评测体系与面试实战指南.md)
