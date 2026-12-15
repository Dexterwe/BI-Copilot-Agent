import { useCallback, useRef, useState } from 'react'
import {
  ChatMessage,
  DrillFilter,
  LLMSettings,
  SchemaRetrievedInfo,
  UiComponentSpec,
} from '../types/agent'

interface SendOptions {
  query: string
  drillFilter?: DrillFilter | null
  llmSettings?: LLMSettings
}

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export function useAgentStream() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isStreaming, setIsStreaming] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  const updateAssistantMsg = useCallback(
    (msgId: string, updater: (prev: ChatMessage) => ChatMessage) => {
      setMessages((prev) => prev.map((m) => (m.id === msgId ? updater(m) : m)))
    },
    []
  )

  const consumeSseStream = useCallback(
    async (response: Response, assistantId: string) => {
      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}: 无法建立流式连接`)
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''

      const dispatchEvent = (eventType: string, rawData: string) => {
        if (!rawData) return
        let payload: Record<string, unknown>
        try {
          payload = JSON.parse(rawData)
        } catch {
          return
        }

        switch (eventType) {
          case 'run_started':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              mode: payload.mode as 'mock' | 'llm',
              modelName: payload.model as string,
            }))
            break

          case 'step':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              statusText: payload.title as string,
            }))
            break

          case 'schema_retrieved':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              schemaInfo: payload as unknown as SchemaRetrievedInfo,
            }))
            break

          case 'tool_call':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              traces: [
                ...m.traces,
                {
                  id: makeId(),
                  tool: payload.tool as 'execute_sql' | 'run_python_analysis',
                  purpose: (payload.purpose as string) || '',
                  codeOrSql: (payload.sql as string) || (payload.code as string) || '',
                  status: 'running',
                },
              ],
            }))
            break

          case 'tool_result':
            updateAssistantMsg(assistantId, (m) => {
              const nextTraces = [...m.traces]
              // Update the last matching running trace
              for (let i = nextTraces.length - 1; i >= 0; i--) {
                if (nextTraces[i].tool === payload.tool && nextTraces[i].status === 'running') {
                  nextTraces[i] = {
                    ...nextTraces[i],
                    status: payload.ok ? 'success' : 'error',
                    elapsed_ms: payload.elapsed_ms as number | undefined,
                    row_count: payload.row_count as number | undefined,
                    error: payload.error as string | undefined,
                  }
                  break
                }
              }
              return { ...m, traces: nextTraces }
            })
            break

          case 'self_heal':
            updateAssistantMsg(assistantId, (m) => {
              const nextTraces = [...m.traces]
              for (let i = nextTraces.length - 1; i >= 0; i--) {
                if (nextTraces[i].tool === payload.tool) {
                  nextTraces[i] = {
                    ...nextTraces[i],
                    status: 'healed',
                    healMessage: payload.message as string,
                  }
                  break
                }
              }
              return {
                ...m,
                statusText: (payload.message as string) || '触发 SQL 自愈修正...',
                traces: nextTraces,
              }
            })
            break

          case 'hitl_required':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              isStreaming: false,
              statusText: '等待人工审批高风险查询...',
              hitl: {
                run_id: payload.run_id as string,
                sql: payload.sql as string,
                purpose: payload.purpose as string,
                risk_level: payload.risk_level as string,
                reason: payload.reason as string,
                suggested_safe_sql: payload.suggested_safe_sql as string | null,
              },
            }))
            break

          case 'ui_component':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              uiComponents: [...m.uiComponents, payload as unknown as UiComponentSpec],
            }))
            break

          case 'text_delta':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              content: m.content + ((payload.delta as string) || ''),
            }))
            break

          case 'error':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              error: (payload.message as string) || '未知错误',
            }))
            break

          case 'done':
            updateAssistantMsg(assistantId, (m) => ({
              ...m,
              isStreaming: false,
              statusText: undefined,
            }))
            break
        }
      }

      while (true) {
        const { value, done } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''

        for (const frame of frames) {
          let evName = 'message'
          const dataLines: string[] = []
          for (const line of frame.split('\n')) {
            if (line.startsWith('event:')) {
              evName = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              dataLines.push(line.slice(5).trim())
            }
          }
          dispatchEvent(evName, dataLines.join('\n'))
        }
      }
    },
    [updateAssistantMsg]
  )

  const sendMessage = useCallback(
    async ({ query, drillFilter, llmSettings }: SendOptions) => {
      if (!query.trim() || isStreaming) return

      const userMsg: ChatMessage = {
        id: makeId(),
        role: 'user',
        content: query.trim(),
        drillFilter: drillFilter || null,
        traces: [],
        uiComponents: [],
      }

      const assistantId = makeId()
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: 'assistant',
        content: '',
        isStreaming: true,
        statusText: '正在建立 Agent 推理连接...',
        traces: [],
        uiComponents: [],
      }

      const historyPayload = messages
        .filter((m) => m.content)
        .slice(-6)
        .map((m) => ({ role: m.role, content: m.content }))

      setMessages((prev) => [...prev, userMsg, assistantMsg])
      setIsStreaming(true)

      const controller = new AbortController()
      abortRef.current = controller

      try {
        const resp = await fetch('/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            query: query.trim(),
            history: historyPayload,
            drill_filter: drillFilter || null,
            llm_config: llmSettings?.api_key
              ? {
                  api_key: llmSettings.api_key,
                  base_url: llmSettings.base_url,
                  model: llmSettings.model,
                }
              : null,
          }),
          signal: controller.signal,
        })
        await consumeSseStream(resp, assistantId)
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          updateAssistantMsg(assistantId, (m) => ({
            ...m,
            isStreaming: false,
            statusText: undefined,
            error: (err as Error).message || '请求失败，请检查后端服务是否启动',
          }))
        }
      } finally {
        setIsStreaming(false)
        updateAssistantMsg(assistantId, (m) => ({ ...m, isStreaming: false }))
      }
    },
    [consumeSseStream, isStreaming, messages, updateAssistantMsg]
  )

  const resumeHitl = useCallback(
    async (
      assistantId: string,
      runId: string,
      decision: 'approve' | 'approve_safe' | 'reject'
    ) => {
      updateAssistantMsg(assistantId, (m) => ({
        ...m,
        isStreaming: true,
        statusText: '正在从 HITL 检查点恢复执行...',
        hitl: m.hitl ? { ...m.hitl, resolved: decision } : undefined,
      }))
      setIsStreaming(true)

      try {
        const resp = await fetch('/api/chat/resume', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ run_id: runId, decision }),
        })
        await consumeSseStream(resp, assistantId)
      } catch (err) {
        updateAssistantMsg(assistantId, (m) => ({
          ...m,
          isStreaming: false,
          error: (err as Error).message,
        }))
      } finally {
        setIsStreaming(false)
        updateAssistantMsg(assistantId, (m) => ({ ...m, isStreaming: false }))
      }
    },
    [consumeSseStream, updateAssistantMsg]
  )

  const clearMessages = useCallback(() => {
    abortRef.current?.abort()
    setMessages([])
    setIsStreaming(false)
  }, [])

  return {
    messages,
    isStreaming,
    sendMessage,
    resumeHitl,
    clearMessages,
  }
}
