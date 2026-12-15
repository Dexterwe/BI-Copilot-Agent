import React, { useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Database,
  RefreshCw,
  Terminal,
  XCircle,
} from 'lucide-react'
import { SchemaRetrievedInfo, ToolTraceItem } from '../types/agent'

interface AgentTraceProps {
  schemaInfo?: SchemaRetrievedInfo
  traces: ToolTraceItem[]
  statusText?: string
  isStreaming?: boolean
}

export const AgentTrace: React.FC<AgentTraceProps> = ({
  schemaInfo,
  traces,
  statusText,
  isStreaming,
}) => {
  const [expanded, setExpanded] = useState(false)

  if (!schemaInfo && traces.length === 0 && !statusText) return null

  const healedCount = traces.filter((t) => t.status === 'healed').length

  return (
    <div className="mb-3 rounded-xl border border-slate-800 bg-slate-900/80 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-3.5 py-2.5 text-left transition hover:bg-slate-800/50"
      >
        <div className="flex flex-wrap items-center gap-2">
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
          )}
          <span className="font-medium text-slate-200">Agent 执行链路</span>

          {schemaInfo && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300 ring-1 ring-emerald-500/20">
              <Database className="h-3 w-3" />
              Schema 裁剪 {schemaInfo.selected_count}/{schemaInfo.total_tables} 表 · 省{' '}
              {schemaInfo.token_stats.saved_percent}% Token
            </span>
          )}

          {traces.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/10 px-2 py-0.5 text-[11px] font-medium text-indigo-300 ring-1 ring-indigo-500/20">
              <Terminal className="h-3 w-3" />
              {traces.length} 次工具执行
            </span>
          )}

          {healedCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300 ring-1 ring-amber-500/30">
              <RefreshCw className="h-3 w-3" />
              已自愈修正 {healedCount} 次
            </span>
          )}

          {isStreaming && statusText && (
            <span className="inline-flex items-center gap-1.5 text-sky-300">
              <span className="h-1.5 w-1.5 animate-ping rounded-full bg-sky-400" />
              {statusText}
            </span>
          )}
        </div>
        <span className="text-[11px] text-slate-500">{expanded ? '收起' : '展开详情'}</span>
      </button>

      {expanded && (
        <div className="space-y-3 border-t border-slate-800 px-3.5 py-3">
          {schemaInfo && (
            <div className="rounded-lg bg-slate-950/70 p-2.5">
              <div className="mb-1.5 flex items-center justify-between text-[11px] text-slate-400">
                <span className="font-semibold text-emerald-300">
                  1. 动态 Schema 检索（BM25/关键词 + 外键 1-hop 扩展）
                </span>
                <span>
                  {schemaInfo.token_stats.full_tokens_est} →{' '}
                  {schemaInfo.token_stats.pruned_tokens_est} tokens
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {schemaInfo.selected_tables.map((t) => (
                  <span
                    key={t.table}
                    className="rounded-md bg-emerald-500/10 px-2 py-1 text-[11px] text-emerald-200 ring-1 ring-emerald-500/20"
                    title={t.reasons.join(' | ')}
                  >
                    <code>{t.table}</code>{' '}
                    <span className="text-emerald-400/80">({t.reasons[0]})</span>
                  </span>
                ))}
              </div>
              <div className="mt-1.5 text-[11px] text-slate-500">
                已裁剪未注入：{schemaInfo.pruned_tables.join(', ')}
              </div>
            </div>
          )}

          {traces.map((t, idx) => (
            <div key={t.id} className="rounded-lg bg-slate-950/70 p-2.5">
              <div className="mb-1.5 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  {t.tool === 'execute_sql' ? (
                    <Database className="h-3.5 w-3.5 text-sky-400" />
                  ) : (
                    <Cpu className="h-3.5 w-3.5 text-purple-400" />
                  )}
                  <span className="font-semibold text-slate-200">
                    步骤 {idx + 1} · {t.tool}
                  </span>
                  {t.purpose && <span className="text-slate-400">— {t.purpose}</span>}
                </div>
                <div className="flex items-center gap-2">
                  {t.elapsed_ms !== undefined && (
                    <span className="text-slate-500">{t.elapsed_ms} ms</span>
                  )}
                  {t.row_count !== undefined && (
                    <span className="text-slate-400">{t.row_count} 行</span>
                  )}
                  {t.status === 'success' && (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  )}
                  {t.status === 'healed' && (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                      <RefreshCw className="h-3 w-3" /> 报错触发自愈
                    </span>
                  )}
                  {t.status === 'error' && <XCircle className="h-3.5 w-3.5 text-rose-400" />}
                </div>
              </div>

              <pre className="overflow-x-auto rounded bg-slate-900 p-2 font-mono text-[11px] leading-relaxed text-sky-200">
                {t.codeOrSql}
              </pre>

              {t.error && (
                <div className="mt-1.5 rounded bg-rose-500/10 px-2 py-1 text-[11px] text-rose-300">
                  {t.error}
                </div>
              )}
              {t.healMessage && (
                <div className="mt-1.5 rounded bg-amber-500/10 px-2 py-1 text-[11px] text-amber-200">
                  ↻ {t.healMessage}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
