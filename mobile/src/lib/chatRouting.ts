import type { AgentAction } from '../services/api'

/** Route location produced by an assistant action chip. */
export interface ActionRoute {
  path: string
  query?: Record<string, string>
}

/**
 * Where an action chip should navigate.
 *
 * `open_task` must carry `mode=detect` for detection records, otherwise the app
 * opens the single-image page with a task id it cannot render. The kind comes
 * from the response (`recognitionTask.kind`), never from guessing.
 */
export function resolveActionRoute(
  action: AgentAction,
  taskKind?: 'classify' | 'detect',
): ActionRoute | null {
  if (action.type === 'locate' && action.slideId) {
    return { path: '/', query: { focus: action.slideId } }
  }
  if (action.type === 'open_recognize') return { path: '/recognize' }
  if (action.type === 'open_task' && action.taskId) {
    return {
      path: '/recognize',
      query: { task: action.taskId, ...(taskKind === 'detect' ? { mode: 'detect' } : {}) },
    }
  }
  return null
}
