export interface SelectedTableMeta {
  table: string
  domain: string
  score: number
  reasons: string[]
}

export interface SchemaRetrievedInfo {
  total_tables: number
  selected_count: number
  selected_tables: SelectedTableMeta[]
  pruned_tables: string[]
  token_stats: {
    full_tokens_est: number
    pruned_tokens_est: number
    saved_percent: number
  }
}

export interface ToolTraceItem {
  id: string
  tool: 'execute_sql' | 'run_python_analysis'
  purpose: string
  codeOrSql: string
  status: 'running' | 'success' | 'error' | 'healed'
  elapsed_ms?: number
  row_count?: number
  error?: string
  healMessage?: string
}

export interface HitlRequest {
  run_id: string
  sql: string
  purpose: string
  risk_level: string
  reason: string
  suggested_safe_sql?: string | null
  resolved?: 'approve' | 'approve_safe' | 'reject'
}

export interface ChartSeries {
  name: string
  data: number[]
  unit?: string
}

export interface KpiCard {
  label: string
  value: string
  delta?: string
}

export interface UiComponentSpec {
  chart_type: 'bar' | 'line' | 'pie' | 'table'
  title: string
  subtitle?: string
  dimension_key?: string
  x_labels: string[]
  series: ChartSeries[]
  kpis?: KpiCard[]
  follow_ups?: string[]
  raw_columns?: string[]
  raw_rows?: Record<string, unknown>[]
}

export interface DrillFilter {
  dimension: string
  value: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  drillFilter?: DrillFilter | null
  mode?: 'mock' | 'llm'
  modelName?: string
  statusText?: string
  isStreaming?: boolean
  schemaInfo?: SchemaRetrievedInfo
  traces: ToolTraceItem[]
  hitl?: HitlRequest
  uiComponents: UiComponentSpec[]
  error?: string
}

export interface LLMSettings {
  api_key: string
  base_url: string
  model: string
}

export interface SchemaTableSummary {
  table: string
  domain: string
  description: string
  columns: { name: string; type: string; desc: string }[]
}
