# BI Copilot Agent（智能数据分析 Agent）

基于 **React + TypeScript + ECharts** 与 **Python FastAPI + SQLite + OpenAI 兼容接口** 构建的端到端问数 Agent，完整覆盖企业级 Agent 与前端 AI 面试核心考点：

1. **动态 Schema 检索与裁剪 (`backend/schema_retriever.py`)**：内置 15 张电商数仓表，通过关键词/字段匹配 + 1-hop 外键扩展，仅把 Top-K 相关表 DDL 注入 Prompt（实测平均节省 **68.9%** Schema Token）。
2. **只读沙盒与自愈循环 (`backend/sandbox.py` & `backend/agent.py`)**：SQLite `?mode=ro` 只读连接 + AST 校验 Python 子进程沙盒；执行报错后将异常堆栈作为 `tool` 消息回传给模型，自动修正重试。
3. **HITL 人工审批挂起与恢复 (`backend/agent.py` & `frontend/src/components/HitlApprovalCard.tsx`)**：静态规则识别全量导出、无 `LIMIT` 明细扫描或高代价跨表 Join，触发 `hitl_required` 挂起断点，前端审批后通过 `/api/chat/resume` 恢复执行。
4. **Generative UI 与图表下钻 (`frontend/src/components/GenerativeChart.tsx`)**：后端通过 `render_chart` 工具流式输出结构化 ECharts 配置与 KPI 卡片；用户点击柱条/扇区可带入结构化筛选条件继续追问。

---

## 📚 分步学习指南（推荐按顺序阅读）

为前端工程师量身编写的图文拆解教程（含 Mermaid 架构图、时序图、源码映射与面试问答）：

| 章节 | 内容主题 | 适合解决什么疑惑 |
|---|---|---|
| [01｜架构全景与前端视角入门](./docs/01-架构全景与前端视角入门.md) | 用前端思维类比 Agent、系统架构图、一次请求的生命周期、项目文件地图 | 刚入门 Agent，想先建立全局画面 |
| [02｜后端核心机制拆解](./docs/02-后端核心机制拆解.md) | 动态 Schema 检索省 Token、SQL/Python 双沙盒防注入、ReAct 与报错自愈循环 | 搞懂后端如何“查表、写 SQL、犯错自修” |
| [03｜HITL 人工审批与断点续跑](./docs/03-HITL人工审批与断点续跑.md) | 高风险 SQL 拦截规则、Checkpoint 挂起、`/api/chat/resume` 断点恢复 | 搞懂“人机协同”在无状态 HTTP 下怎么落地 |
| [04｜前端流式通信与 Generative UI](./docs/04-前端流式通信与Generative-UI.md) | `fetch + ReadableStream` 拆包原理、10 种 SSE 事件、ECharts 动态渲染与点击下钻 | 前端面试核心：手写流式解析与生成式 UI |
| [05｜评测体系与面试实战指南](./docs/05-评测体系与面试实战指南.md) | `eval.py` 自动化评测拆解、简历写法模板、6 个高频面试题高分答法、进阶作业 | 准备简历与面试冲刺 |

---

## 🚀 一键启动

### 1. 启动后端（FastAPI）
```bash
cd backend
.venv/bin/uvicorn main:app --reload --port 8000
```
> 默认内置 **Demo Mock 引擎**（真实执行本地 SQLite 与 Python 沙盒，无需 API Key 即可体验完整链路）。如需接入 DeepSeek / OpenAI / 通义千问，可在前端左侧栏「模型 API 配置」填入 Key，或复制 `backend/.env.example` 为 `backend/.env`。

### 2. 启动前端（Vite + React）
```bash
cd frontend
PATH="/Users/centurygame/.nvm/versions/node/v22.17.0/bin:$PATH" npm run dev
```
打开浏览器访问 `http://localhost:5173`。

### 3. 运行自动化评测脚本
```bash
cd backend
.venv/bin/python eval.py
```
