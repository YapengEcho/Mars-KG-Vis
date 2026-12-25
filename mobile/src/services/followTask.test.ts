import { afterEach, expect, it, vi } from 'vitest'
import { followTask } from './followTask'
import { recognitionImage } from './recognition'

vi.mock('./recognition', () => ({ recognitionImage: vi.fn() }))
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

it('delivers a ready result before a slow preview and discards stale images', async () => {
  vi.useFakeTimers()
  const controller = new AbortController()
  let resolve!: (blob: Blob) => void
  const promise = new Promise<Blob>((done) => {
    resolve = done
  })
  vi.mocked(recognitionImage).mockReturnValueOnce(promise)
  const read = vi
    .fn()
    .mockResolvedValueOnce({ status: 'running' })
    .mockResolvedValue({ status: 'completed' })
  const update = vi.fn(),
    preview = vi.fn()
  const finished = followTask('one', controller.signal, read, update, preview, vi.fn())
  await vi.advanceTimersByTimeAsync(250)
  expect(update).toHaveBeenLastCalledWith({ status: 'completed' })
  await finished
  controller.abort()
  resolve(new Blob())
  await vi.advanceTimersByTimeAsync(2000)
  expect(preview).not.toHaveBeenCalled()
  expect(read).toHaveBeenCalledTimes(2)
})

it('backs off and stops checking on navigation', async () => {
  vi.useFakeTimers()
  vi.mocked(recognitionImage).mockRejectedValueOnce(new Error('preview'))
  const controller = new AbortController()
  const read = vi.fn().mockResolvedValue({ status: 'queued' })
  const failed = vi.fn()
  const finished = followTask('two', controller.signal, read, vi.fn(), vi.fn(), failed)
  await vi.advanceTimersByTimeAsync(1749)
  expect(read).toHaveBeenCalledTimes(3)
  expect(failed).toHaveBeenCalledOnce()
  controller.abort()
  await finished
  await vi.advanceTimersByTimeAsync(2000)
  expect(read).toHaveBeenCalledTimes(3)
})
