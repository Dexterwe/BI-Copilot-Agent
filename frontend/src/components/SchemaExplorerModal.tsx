import React, { useEffect, useState } from 'react'
import { Database, X } from 'lucide-react'
import { SchemaTableSummary } from '../types/agent'

interface SchemaExplorerModalProps {
  open: boolean
  onClose: () => void
}

export const SchemaExplorerModal: React.FC<SchemaExplorerModalProps> = ({ open, onClose }) => {
  const [tables, setTables] = useState<SchemaTableSummary[]>([])

  useEffect(() => {
    if (!open || tables.length > 0) return
    fetch('/api/schema')
      .then((r) => r.json())
      .then((data) => setTables(data.tables || []))
      .catch(() => {})
  }, [open, tables.length])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="flex max-h-[85vh] w-full max-w-4xl flex-col rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">
              内置业务数仓 Schema（共 {tables.length} 张表 · 动态检索裁剪池）
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 overflow-y-auto p-5 md:grid-cols-2">
          {tables.map((t) => (
            <div key={t.table} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="mb-1 flex items-center justify-between">
                <code className="text-xs font-bold text-sky-300">{t.table}</code>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                  {t.domain}
                </span>
              </div>
              <p className="mb-2.5 text-[11px] text-slate-400">{t.description}</p>
              <div className="space-y-1">
                {t.columns.map((c) => (
                  <div key={c.name} className="flex items-baseline justify-between gap-2 text-[11px]">
                    <span className="font-mono text-slate-200">{c.name}</span>
                    <span className="truncate text-slate-500">{c.desc}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
