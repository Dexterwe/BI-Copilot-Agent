import React, { useEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import { BarChart3, Filter, Sparkles, Table as TableIcon } from 'lucide-react'
import { DrillFilter, UiComponentSpec } from '../types/agent'

interface GenerativeChartProps {
  spec: UiComponentSpec
  onDrillSelect: (filter: DrillFilter) => void
  onFollowUpClick: (prompt: string) => void
}

const PALETTE = ['#38bdf8', '#818cf8', '#34d399', '#fbbf24', '#f472b6', '#a78bfa']

export const GenerativeChart: React.FC<GenerativeChartProps> = ({
  spec,
  onDrillSelect,
  onFollowUpClick,
}) => {
  const chartContainerRef = useRef<HTMLDivElement | null>(null)
  const [viewMode, setViewMode] = useState<'chart' | 'table'>(
    spec.chart_type === 'table' ? 'table' : 'chart'
  )

  useEffect(() => {
    if (viewMode !== 'chart' || spec.chart_type === 'table' || !chartContainerRef.current) {
      return
    }

    const chart = echarts.init(chartContainerRef.current)

    const option: echarts.EChartsOption =
      spec.chart_type === 'pie'
        ? {
            color: PALETTE,
            backgroundColor: 'transparent',
            tooltip: {
              trigger: 'item',
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              textStyle: { color: '#f8fafc', fontSize: 12 },
              formatter: '{b}: {c} ({d}%)',
            },
            legend: {
              bottom: 0,
              textStyle: { color: '#94a3b8', fontSize: 11 },
            },
            series: [
              {
                name: spec.series[0]?.name || '数值',
                type: 'pie',
                radius: ['42%', '70%'],
                center: ['50%', '45%'],
                itemStyle: { borderRadius: 6, borderColor: '#0f172a', borderWidth: 2 },
                label: { color: '#cbd5e1', fontSize: 11 },
                data: spec.x_labels.map((label, idx) => ({
                  name: label,
                  value: spec.series[0]?.data[idx] ?? 0,
                })),
              },
            ],
          }
        : {
            color: PALETTE,
            backgroundColor: 'transparent',
            tooltip: {
              trigger: 'axis',
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              textStyle: { color: '#f8fafc', fontSize: 12 },
            },
            legend: {
              top: 0,
              right: 0,
              textStyle: { color: '#94a3b8', fontSize: 11 },
            },
            grid: { left: 48, right: 20, top: 38, bottom: 32, containLabel: true },
            xAxis: {
              type: 'category',
              data: spec.x_labels,
              axisLine: { lineStyle: { color: '#334155' } },
              axisLabel: { color: '#94a3b8', fontSize: 11 },
            },
            yAxis: {
              type: 'value',
              splitLine: { lineStyle: { color: '#1e293b' } },
              axisLabel: { color: '#94a3b8', fontSize: 11 },
            },
            series: spec.series.map((s) => ({
              name: s.name,
              type: spec.chart_type === 'line' ? 'line' : 'bar',
              smooth: spec.chart_type === 'line',
              barMaxWidth: 34,
              itemStyle: spec.chart_type === 'bar' ? { borderRadius: [6, 6, 0, 0] } : undefined,
              areaStyle:
                spec.chart_type === 'line'
                  ? {
                      color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                        { offset: 0, color: 'rgba(56, 189, 248, 0.28)' },
                        { offset: 1, color: 'rgba(56, 189, 248, 0.01)' },
                      ]),
                    }
                  : undefined,
              data: s.data,
            })),
          }

    chart.setOption(option)

    const handleClick = (params: echarts.ECElementEvent) => {
      if (params.name) {
        onDrillSelect({
          dimension: spec.dimension_key || 'dimension',
          value: String(params.name),
        })
      }
    }
    chart.on('click', handleClick)

    const handleResize = () => chart.resize()
    window.addEventListener('resize', handleResize)

    return () => {
      chart.off('click', handleClick)
      window.removeEventListener('resize', handleResize)
      chart.dispose()
    }
  }, [spec, viewMode, onDrillSelect])

  const hasTableData = Boolean(spec.raw_columns?.length && spec.raw_rows?.length)

  return (
    <div className="my-3 rounded-2xl border border-slate-800 bg-slate-900/90 p-4 shadow-lg">
      {/* Header */}
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-white">{spec.title}</h3>
          {spec.subtitle && <p className="mt-0.5 text-xs text-slate-400">{spec.subtitle}</p>}
        </div>

        <div className="flex items-center gap-1.5">
          {spec.chart_type !== 'table' && (
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300">
              <Filter className="h-3 w-3" />
              点击图表元素可下钻
            </span>
          )}
          {hasTableData && spec.chart_type !== 'table' && (
            <div className="flex rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setViewMode('chart')}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-1 transition ${
                  viewMode === 'chart' ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <BarChart3 className="h-3 w-3" /> 图表
              </button>
              <button
                type="button"
                onClick={() => setViewMode('table')}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-1 transition ${
                  viewMode === 'table' ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <TableIcon className="h-3 w-3" /> 数据
              </button>
            </div>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      {spec.kpis && spec.kpis.length > 0 && (
        <div className="mb-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
          {spec.kpis.map((kpi, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2.5"
            >
              <div className="text-[11px] text-slate-400">{kpi.label}</div>
              <div className="mt-0.5 text-base font-bold text-white">{kpi.value}</div>
              {kpi.delta && <div className="mt-0.5 text-[11px] text-sky-400">{kpi.delta}</div>}
            </div>
          ))}
        </div>
      )}

      {/* Main Chart or Table */}
      {viewMode === 'chart' && spec.chart_type !== 'table' ? (
        <div ref={chartContainerRef} className="h-64 w-full cursor-pointer" />
      ) : hasTableData ? (
        <div className="max-h-72 overflow-auto rounded-xl border border-slate-800 bg-slate-950/60">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 bg-slate-900 text-slate-300">
              <tr>
                {spec.raw_columns!.map((col) => (
                  <th key={col} className="border-b border-slate-800 px-3 py-2 font-medium">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-slate-300">
              {spec.raw_rows!.slice(0, 50).map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-slate-800/40">
                  {spec.raw_columns!.map((col) => (
                    <td key={col} className="whitespace-nowrap px-3 py-1.5">
                      {String(row[col] ?? '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Follow-up Suggestion Chips */}
      {spec.follow_ups && spec.follow_ups.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 pt-3">
          <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
            <Sparkles className="h-3 w-3 text-indigo-400" />
            推荐追问：
          </span>
          {spec.follow_ups.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => onFollowUpClick(q)}
              className="rounded-full border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-[11px] text-slate-200 transition hover:border-sky-500/50 hover:bg-sky-500/10 hover:text-sky-200"
            >
              {q}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
