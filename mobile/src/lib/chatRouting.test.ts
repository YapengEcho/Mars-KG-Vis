import { describe, expect, it } from 'vitest'
import { resolveActionRoute } from './chatRouting'

const DETECT_ID = 'a'.repeat(32)
const CLASSIFY_ID = 'b'.repeat(32)

describe('assistant action routing', () => {
  it('focuses the catalogue map for a locate action', () => {
    expect(resolveActionRoute({ type: 'locate', slideId: 'demo-001' })).toEqual({
      path: '/',
      query: { focus: 'demo-001' },
    })
  })

  it('opens the recognition page for open_recognize', () => {
    expect(resolveActionRoute({ type: 'open_recognize' })).toEqual({ path: '/recognize' })
  })

  it('reopens a detection task in detection mode', () => {
    expect(resolveActionRoute({ type: 'open_task', taskId: DETECT_ID }, 'detect')).toEqual({
      path: '/recognize',
      query: { task: DETECT_ID, mode: 'detect' },
    })
  })

  it('reopens a single-image task without a mode', () => {
    expect(resolveActionRoute({ type: 'open_task', taskId: CLASSIFY_ID }, 'classify')).toEqual({
      path: '/recognize',
      query: { task: CLASSIFY_ID },
    })
  })

  it('ignores actions without a target', () => {
    expect(resolveActionRoute({ type: 'locate' })).toBeNull()
    expect(resolveActionRoute({ type: 'open_task' })).toBeNull()
  })
})
