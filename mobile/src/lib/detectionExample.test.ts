import { afterEach, expect, it, vi } from 'vitest'
import { fetchDetectionExample } from './detectionExample'

const sample = {
  sourceId: 482,
  imagePath: '/detection-example/ctx-0482-abcdef123456.png',
  width: 832,
  height: 832,
  box: [10, 20, 300, 400],
  prediction: 'CL',
}
function read(response: Response) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
  return fetchDetectionExample(new AbortController().signal)
}
afterEach(() => {
  vi.unstubAllGlobals()
})
it('accepts a deployed CTX example', async () => {
  expect(await read(Response.json(sample))).toEqual(sample)
})
it('ignores a missing manifest or an HTML fallback', async () => {
  expect(await read(new Response(null, { status: 404 }))).toBeNull()
  expect(await read(new Response('<html/>'))).toBeNull()
})
it.each([
  { box: [20, 0, 10, 50] },
  { box: [0, 0, 833, 30] },
  { imagePath: 'https://example.com/image.png' },
  { prediction: 'unknown' },
])('rejects invalid example data %o', async (override) => {
  expect(await read(Response.json({ ...sample, ...override }))).toBeNull()
})
