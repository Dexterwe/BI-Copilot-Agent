import React from 'react'
import { AlertTriangle, Check, ShieldAlert, X } from 'lucide-react'
import { HitlRequest } from '../types/agent'

interface HitlApprovalCardProps {
  hitl: HitlRequest
  onDecision: (decision: 'approve' | 'approve_safe' | 'reject') => void
}

export const HitlApprovalCard: React.FC<HitlApprovalCardProps> = ({ hitl, onDecision }) => {
  const isResolved = Boolean(hitl.resolved)

  return (
    <div className="my-3 rounded-xl border border-amber-500/40 bg-amber-950/20 p-4 text-xs">
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-center gap-2 font-semibold text-amber-300">
          <ShieldAlert className="h-4 w-4" />
          <span>HITL 人工审批拦截 · 高风险数据查询</span>
        </div>
        <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-medium text-amber-200">
          Checkpoint: {hitl.run_id}
        </span>
      </div>

      <p className="mb-2.5 flex items-start gap-1.5 text-amber-100/90">
        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
        <span>{hitl.reason}</span>
      </p>

      <div className="mb-3">
        <div className="mb-1 text-[11px] text-slate-400">待执行 SQL 预览：</div>
        <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[11px] text-amber-100">
          {hitl.sql}
        </pre>
      </div>

      {isResolved ? (
        <div className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800/80 px-3 py-1.5 text-slate-300">
          <Check className="h-3.5 w-3.5 text-emerald-400" />
          已处理决策：
          <span className="font-semibold text-white">
            {hitl.resolved === 'approve_safe'
              ? '按安全限制 (LIMIT 50) 放行'
              : hitl.resolved === 'approve'
                ? '原样放行执行'
                : '已拒绝执行'}
          </span>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          {hitl.suggested_safe_sql && (
            <button
              type="button"
              onClick={() => onDecision('approve_safe')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white transition hover:bg-emerald-500"
            >
              <Check className="h-3.5 w-3.5" />
              安全放行 (自动加 LIMIT 50)
            </button>
          )}
          <button
            type="button"
            onClick={() => onDecision('approve')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 font-medium text-amber-200 transition hover:bg-amber-500/25"
          >
            原样批准执行
          </button>
          <button
            type="button"
            onClick={() => onDecision('reject')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 font-medium text-rose-300 transition hover:bg-rose-500/20"
          >
            <X className="h-3.5 w-3.5" />
            拒绝执行
          </button>
        </div>
      )}
    </div>
  )
}
