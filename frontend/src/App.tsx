import React, { useEffect, useRef, useState } from 'react'
import {
  Activity,
  Bot,
  Database,
  Filter,
  KeyRound,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
  X,
} from 'lucide-react'
import { AgentTrace } from './components/AgentTrace'
import { GenerativeChart } from './components/GenerativeChart'
import { HitlApprovalCard } from './components/HitlApprovalCard'
import { SchemaExplorerModal } from './components/SchemaExplorerModal'
import { useAgentStream } from './hooks/useAgentStream'
import { DrillFilter, LLMSettings } from './types/agent'

const PRESET_PROMPTS = [
  {
    label: '月度 GMV 趋势',
    tag: 'Line + Python 沙盒',
    prompt: '分析2026年各月 GMV 趋势与大促峰值',
  },
  {
    label: '品类销售额与毛利',
    tag: '多表 JOIN + 图表下钻',
    prompt: '统计各商品品类的销售额与毛利额对比',
  },
  {
    label: '渠道投放 ROI',
    tag: 'CTE 归因分析',
    prompt: '分析各获客渠道的成交额与广告 ROI',
  },
  {
    label: '退款原因分析',
    tag: '演示 SQL 自愈',
    prompt: '统计退款原因构成分布（演示 SQL 自愈）',
  },
  {
    label: '导出全量订单明细',
    tag: '演示 HITL 审批',
    prompt: '导出全量订单明细数据',
  },
]

function renderFormattedText(text: string): React.ReactNode {
  // Lightweight safe formatting for **bold** and `code` and newlines
  return text.split('\n').map((line, lineIdx) => {
    const tokens = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    return (
      <p key={lineIdx} className={lineIdx > 0 ? 'mt-2' : ''}>
        {tokens.map((tok, i) => {
          if (tok.startsWith('**') && tok.endsWith('**')) {
            return (
              <strong key={i} className="font-semibold text-white">
                {tok.slice(2, -2)}
              </strong>
            )
          }
          if (tok.startsWith('`') && tok.endsWith('`')) {
            return (
              <code
                key={i}
                className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[12px] text-sky-300"
              >
                {tok.slice(1, -1)}
              </code>
            )
          }
          return <React.Fragment key={i}>{tok}</React.Fragment>
        })}
      </p>
    )
  })
}

export default function App() {
  const { messages, isStreaming, sendMessage, resumeHitl, clearMessages } = useAgentStream()
  const [input, setInput] = useState('')
  const [drillFilter, setDrillFilter] = useState<DrillFilter | null>(null)
  const [schemaOpen, setSchemaOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [backendStatus, setBackendStatus] = useState<'checking' | 'ok' | 'down'>('checking')

  const [llmSettings, setLlmSettings] = useState<LLMSettings>(() => {
    try {
      const saved = localStorage.getItem('bi_copilot_llm_settings')
      if (saved) return JSON.parse(saved)
    } catch {
      // ignore storage errors
    }
    return {
      api_key: '',
      base_url: 'https://api.deepseek.com/v1',
      model: 'deepseek-chat',
    }
  })

  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? setBackendStatus('ok') : setBackendStatus('down')))
      .catch(() => setBackendStatus('down'))
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const saveSettings = (next: LLMSettings) => {
    setLlmSettings(next)
    try {
      localStorage.setItem('bi_copilot_llm_settings', JSON.stringify(next))
    } catch {
      // ignore
    }
  }

  const handleSend = (overridePrompt?: string, overrideFilter?: DrillFilter | null) => {
    const text = (overridePrompt ?? input).trim()
    if (!text || isStreaming) return
    const activeFilter = overrideFilter !== undefined ? overrideFilter : drillFilter
    sendMessage({
      query: text,
      drillFilter: activeFilter,
      llmSettings,
    })
    if (!overridePrompt) setInput('')
    setDrillFilter(null)
  }

  const handleDrillSelect = (filter: DrillFilter) => {
    setDrillFilter(filter)
    setInput(`下钻分析 ${filter.value} 的详细趋势与表现`)
  }

  const isLiveMode = Boolean(llmSettings.api_key.trim())

  return (
    <div className="flex h-screen w-full overflow-hidden bg-slate-950 text-slate-100">
      {/* Left Sidebar */}
      <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-800/80 bg-slate-900/50 p-4 lg:flex">
        <div className="mb-5 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 shadow-lg shadow-sky-500/20">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-tight text-white">BI Copilot Agent</h1>
            <p className="text-[11px] text-slate-400">Text2SQL · 自愈 · HITL · GenUI</p>
          </div>
        </div>

        {/* Status Pill */}
        <div className="mb-4 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">后端状态</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                backendStatus === 'ok'
                  ? 'text-emerald-400'
                  : backendStatus === 'down'
                    ? 'text-rose-400'
                    : 'text-slate-400'
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendStatus === 'ok' ? 'bg-emerald-400' : 'bg-rose-400'
                }`}
              />
              {backendStatus === 'ok' ? 'FastAPI 已连接' : backendStatus === 'down' ? '未连接' : '检测中'}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-slate-400">推理模式</span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-sky-300">
              {isLiveMode ? llmSettings.model : '内置 Demo Agent'}
            </span>
          </div>
        </div>

        {/* Quick Prompts */}
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          面试核心能力演示场景
        </div>
        <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
          {PRESET_PROMPTS.map((item) => (
            <button
              key={item.label}
              type="button"
              disabled={isStreaming}
              onClick={() => handleSend(item.prompt, null)}
              className="w-full rounded-xl border border-slate-800/80 bg-slate-900/70 p-2.5 text-left transition hover:border-sky-500/40 hover:bg-slate-800/70 disabled:opacity-50"
            >
              <div className="text-xs font-medium text-slate-200">{item.label}</div>
              <div className="mt-1 inline-block rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300">
                {item.tag}
              </div>
            </button>
          ))}
        </div>

        {/* Footer Actions */}
        <div className="mt-3 space-y-2 border-t border-slate-800 pt-3">
          <button
            type="button"
            onClick={() => setSchemaOpen(true)}
            className="flex w-full items-center justify-between rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-300 transition hover:bg-slate-800"
          >
            <span className="flex items-center gap-2">
              <Database className="h-3.5 w-3.5 text-emerald-400" />
              查看 15 张数仓表 Schema
            </span>
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen((v) => !v)}
            className="flex w-full items-center justify-between rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-300 transition hover:bg-slate-800"
          >
            <span className="flex items-center gap-2">
              <KeyRound className="h-3.5 w-3.5 text-amber-400" />
              模型 API 配置
            </span>
            <span className="text-[10px] text-slate-500">{isLiveMode ? 'Live' : 'Mock'}</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex flex-1 flex-col overflow-hidden">
        {/* Top Bar */}
        <header className="flex items-center justify-between border-b border-slate-800/80 bg-slate-950/80 px-5 py-3 backdrop-blur">
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-white lg:hidden">BI Copilot Agent</span>
            <div className="hidden items-center gap-2 text-xs text-slate-400 sm:flex">
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 ring-1 ring-slate-800">
                <Database className="h-3 w-3 text-emerald-400" /> 动态 Schema 裁剪
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 ring-1 ring-slate-800">
                <RefreshCw className="h-3 w-3 text-amber-400" /> SQL/Python 自愈循环
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 ring-1 ring-slate-800">
                <ShieldCheck className="h-3 w-3 text-sky-400" /> HITL 挂起审批
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 ring-1 ring-slate-800">
                <Activity className="h-3 w-3 text-indigo-400" /> Generative UI 下钻
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSettingsOpen((v) => !v)}
              className="rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              模型配置
            </button>
            <button
              type="button"
              onClick={clearMessages}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
            >
              <Trash2 className="h-3.5 w-3.5" />
              清空对话
            </button>
          </div>
        </header>

        {/* Optional LLM Config Drawer */}
        {settingsOpen && (
          <div className="border-b border-slate-800 bg-slate-900/90 px-5 py-3 text-xs">
            <div className="mx-auto flex max-w-4xl flex-wrap items-end gap-3">
              <div className="min-w-[200px] flex-1">
                <label className="mb-1 block text-slate-400">
                  API Key（留空则使用内置 Demo 引擎，真实跑本地 SQLite + 沙盒）
                </label>
                <input
                  type="password"
                  value={llmSettings.api_key}
                  onChange={(e) => saveSettings({ ...llmSettings, api_key: e.target.value })}
                  placeholder="sk-..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-100 outline-none focus:border-sky-500"
                />
              </div>
              <div className="min-w-[200px] flex-1">
                <label className="mb-1 block text-slate-400">Base URL（OpenAI 兼容）</label>
                <input
                  type="text"
                  value={llmSettings.base_url}
                  onChange={(e) => saveSettings({ ...llmSettings, base_url: e.target.value })}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-100 outline-none focus:border-sky-500"
                />
              </div>
              <div className="w-44">
                <label className="mb-1 block text-slate-400">Model</label>
                <input
                  type="text"
                  value={llmSettings.model}
                  onChange={(e) => saveSettings({ ...llmSettings, model: e.target.value })}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-100 outline-none focus:border-sky-500"
                />
              </div>
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                className="rounded-lg bg-sky-600 px-3 py-1.5 font-medium text-white hover:bg-sky-500"
              >
                完成
              </button>
            </div>
          </div>
        )}

        {/* Messages Area */}
        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-4xl space-y-6">
            {messages.length === 0 ? (
              <div className="mt-10 rounded-3xl border border-slate-800/80 bg-slate-900/40 p-8 text-center">
                <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-500/20 to-indigo-500/20 ring-1 ring-sky-500/30">
                  <Bot className="h-6 w-6 text-sky-400" />
                </div>
                <h2 className="text-lg font-semibold text-white">
                  欢迎使用 BI Copilot 智能数据分析 Agent
                </h2>
                <p className="mx-auto mt-2 max-w-xl text-xs leading-relaxed text-slate-400">
                  输入任何自然语言业务问题，Agent 会自动完成{' '}
                  <span className="text-emerald-300">Schema 动态检索裁剪</span> →{' '}
                  <span className="text-sky-300">只读 SQL / Python 沙盒执行</span> →{' '}
                  <span className="text-amber-300">报错自愈与 HITL 审批</span> →{' '}
                  <span className="text-indigo-300">流式 Generative UI 交互图表渲染</span>。
                </p>

                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {PRESET_PROMPTS.map((item) => (
                    <button
                      key={item.label}
                      type="button"
                      onClick={() => handleSend(item.prompt, null)}
                      className="rounded-xl border border-slate-700/80 bg-slate-900 px-3.5 py-2 text-xs text-slate-200 transition hover:border-sky-500/50 hover:bg-slate-800"
                    >
                      {item.label}
                      <span className="ml-1.5 text-[10px] text-sky-400">({item.tag})</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {msg.role === 'assistant' && (
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[88%] flex-1 ${
                      msg.role === 'user' ? 'flex flex-col items-end' : ''
                    }`}
                  >
                    {msg.role === 'user' ? (
                      <div className="rounded-2xl rounded-tr-sm bg-sky-600 px-4 py-2.5 text-sm text-white shadow">
                        {msg.drillFilter && (
                          <div className="mb-1.5 inline-flex items-center gap-1 rounded-full bg-sky-700/90 px-2 py-0.5 text-[11px] text-sky-100">
                            <Filter className="h-3 w-3" />
                            下钻筛选: {msg.drillFilter.dimension} = {msg.drillFilter.value}
                          </div>
                        )}
                        <div>{msg.content}</div>
                      </div>
                    ) : (
                      <div className="w-full">
                        {/* Execution Trace & Schema Pruning Telemetry */}
                        <AgentTrace
                          schemaInfo={msg.schemaInfo}
                          traces={msg.traces}
                          statusText={msg.statusText}
                          isStreaming={msg.isStreaming}
                        />

                        {/* HITL Gate Card */}
                        {msg.hitl && (
                          <HitlApprovalCard
                            hitl={msg.hitl}
                            onDecision={(decision) =>
                              resumeHitl(msg.id, msg.hitl!.run_id, decision)
                            }
                          />
                        )}

                        {/* Generative UI Charts */}
                        {msg.uiComponents.map((spec, idx) => (
                          <GenerativeChart
                            key={idx}
                            spec={spec}
                            onDrillSelect={handleDrillSelect}
                            onFollowUpClick={(q) => handleSend(q, null)}
                          />
                        ))}

                        {/* Narrative Insights */}
                        {(msg.content || msg.error) && (
                          <div className="rounded-2xl rounded-tl-sm border border-slate-800/80 bg-slate-900/70 px-4 py-3 text-sm leading-relaxed text-slate-200">
                            {msg.content && renderFormattedText(msg.content)}
                            {msg.error && (
                              <div className="mt-2 rounded-lg bg-rose-500/10 p-2 text-xs text-rose-300">
                                {msg.error}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {msg.role === 'user' && (
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-800 text-slate-300">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              ))
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        {/* Bottom Composer */}
        <div className="border-t border-slate-800/80 bg-slate-950/90 px-4 py-3">
          <div className="mx-auto max-w-4xl">
            {drillFilter && (
              <div className="mb-2 flex items-center justify-between rounded-xl border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs text-sky-200">
                <span className="flex items-center gap-1.5">
                  <Filter className="h-3.5 w-3.5 text-sky-400" />
                  已选中图表下钻条件：
                  <strong className="text-white">
                    {drillFilter.dimension} = {drillFilter.value}
                  </strong>
                  （发送消息时会自动作为结构化上下文注入 SQL）
                </span>
                <button
                  type="button"
                  onClick={() => setDrillFilter(null)}
                  className="rounded p-0.5 hover:bg-sky-500/20"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault()
                handleSend()
              }}
              className="flex items-center gap-2 rounded-2xl border border-slate-800 bg-slate-900 px-3 py-2 focus-within:border-sky-500/60"
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="输入业务分析问题，例如：统计各商品品类的销售额与毛利额对比..."
                className="flex-1 bg-transparent px-2 text-sm text-slate-100 placeholder-slate-500 outline-none"
              />
              <button
                type="submit"
                disabled={isStreaming || !input.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" />
                {isStreaming ? '分析中...' : '发送'}
              </button>
            </form>
          </div>
        </div>
      </main>

      <SchemaExplorerModal open={schemaOpen} onClose={() => setSchemaOpen(false)} />
    </div>
  )
}
