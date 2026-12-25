import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import * as THREE from 'three'
import { CtxSurface } from './ctxSurface'
import { CTX_SERVICE, ctxAncestor } from './ctxTiles'
import { lonLatToCartesian } from './marsCoordinates'

let scene: THREE.Scene
let layer: CtxSurface
let states: string[]
let visibleLevels: (number | null)[]
const tile = { level: 2, row: 0, col: 2 }
const image = () =>
  new Response(new Blob(['fixture'], { type: 'image/png' }), {
    headers: { 'content-type': 'image/png' },
  })

beforeEach(() => {
  vi.stubGlobal('window', Object.assign(new EventTarget(), { setTimeout, clearTimeout }))
  vi.stubGlobal('navigator', { onLine: true })
  vi.stubGlobal(
    'Image',
    class {
      async decode() {}
    },
  )
  scene = new THREE.Scene()
  states = []
  visibleLevels = []
  layer = new CtxSurface(scene, (state, level) => {
    states.push(state)
    visibleLevels.push(level)
  })
})
afterEach(() => {
  layer.dispose()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('drapes the north-west image corner at its geographic coordinate and clips polar UVs', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => image()),
  )
  layer.update(true, [tile])
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  const mesh = scene.children[0]!.children[0] as THREE.Mesh<THREE.SphereGeometry>
  const vertex = new THREE.Vector3()
    .fromBufferAttribute(mesh.geometry.getAttribute('position'), 0)
    .normalize()
  const expected = new THREE.Vector3(...lonLatToCartesian(-90, 88))
  expect(vertex.distanceTo(expected)).toBeLessThan(1e-6)
  expect(mesh.geometry.getAttribute('uv').getY(0)).toBeCloseTo(43 / 45)
  const east = new THREE.Vector3()
    .fromBufferAttribute(
      mesh.geometry.getAttribute('position'),
      mesh.geometry.parameters.widthSegments,
    )
    .normalize()
  expect(east.distanceTo(new THREE.Vector3(...lonLatToCartesian(-45, 88)))).toBeLessThan(1e-6)
  layer.update(false, [])
  expect(mesh.visible).toBe(false)
  layer.update(true, [tile])
  expect(states.at(-1)).toBe('ready')
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('reports a network failure, supports retry and releases the layer', async () => {
  const fetchTile = vi
    .fn()
    .mockResolvedValueOnce(new Response('', { status: 503 }))
    .mockResolvedValueOnce(image())
  vi.stubGlobal('fetch', fetchTile)
  layer.update(true, [tile])
  await vi.waitFor(() => expect(states.at(-1)).toBe('unavailable'))
  layer.retry()
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  layer.dispose()
  expect(scene.children).toHaveLength(0)
})

it('caps simultaneous requests and discards late responses on reset', async () => {
  const pending: Array<{ signal: AbortSignal; complete: (response: Response) => void }> = []
  vi.stubGlobal(
    'fetch',
    (_url: string, init: RequestInit) =>
      new Promise<Response>((complete) => {
        pending.push({ signal: init.signal!, complete })
      }),
  )
  layer.update(
    true,
    Array.from({ length: 7 }, (_, col) => ({ ...tile, col })),
  )
  expect(pending).toHaveLength(4)
  layer.update(false, [])
  expect(pending.every(({ signal }) => signal.aborted)).toBe(true)
  pending.forEach(({ complete }) => complete(image()))
  await new Promise((done) => setTimeout(done, 0))
  expect(scene.children[0]!.children).toHaveLength(0)
  expect(states.at(-1)).toBe('off')
})

it('loads native tiles together, sharing a fallback only when needed', async () => {
  const pending = new Map<string, (response: Response) => void>()
  vi.stubGlobal(
    'fetch',
    (url: string) =>
      new Promise<Response>((resolve) => {
        pending.set(url.slice((CTX_SERVICE + '/tile/').length), resolve)
      }),
  )
  const target = { level: 12, row: 2159, col: 2230 }
  const sibling = { ...target, col: 2231 }
  layer.update(true, [target, sibling])
  async function complete(key: string, response = image()) {
    expect(pending.has(key)).toBe(true)
    pending.get(key)!(response)
    pending.delete(key)
    await new Promise((done) => setTimeout(done, 0))
  }
  expect([...pending.keys()]).toEqual(['12/2159/2230', '12/2159/2231'])
  await complete('12/2159/2230')
  expect(states.at(-1)).toBe('loading')
  expect(visibleLevels.at(-1)).toBe(12)
  await complete('12/2159/2231', new Response('', { status: 404 }))
  expect([...pending.keys()]).toEqual(['9/269/278'])
  await complete('9/269/278')
  expect(states.at(-1)).toBe('partial')
  const visibleOrders = () =>
    scene.children[0]!.children.filter((m) => m.visible).map((m) => m.renderOrder)
  expect(visibleOrders().sort((a, b) => a - b)).toEqual([10, 13])
  layer.retry()
  await complete('12/2159/2231')
  expect(states.at(-1)).toBe('ready')
  layer.update(true, [ctxAncestor(target, 7)])
  expect(visibleOrders()).toContain(13)
  await complete('7/67/69')
  expect(visibleOrders()).toEqual([8])
  expect(visibleLevels.at(-1)).toBe(7)
})

it('handles offline and hidden views without starting new requests and resumes on return', async () => {
  const fetchTile = vi.fn(async () => image())
  vi.stubGlobal('fetch', fetchTile)
  vi.stubGlobal('navigator', { onLine: false })
  window.dispatchEvent(new Event('offline'))
  layer.update(true, [tile])
  expect(states.at(-1)).toBe('unavailable')
  expect(fetchTile).not.toHaveBeenCalled()
  layer.setPaused(true)
  vi.stubGlobal('navigator', { onLine: true })
  window.dispatchEvent(new Event('online'))
  expect(fetchTile).not.toHaveBeenCalled()
  layer.setPaused(false)
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  expect(fetchTile).toHaveBeenCalledTimes(1)
  layer.dispose()
  window.dispatchEvent(new Event('offline'))
  expect(scene.children).toHaveLength(0)
})

it('stops a deep request chain at the first transport failure and retries on demand', async () => {
  const fetchTile = vi
    .fn(async () => image())
    .mockRejectedValueOnce(new TypeError('Failed to fetch'))
  vi.stubGlobal('fetch', fetchTile)
  layer.update(true, [{ level: 12, row: 2050, col: 3100 }])
  await vi.waitFor(() => expect(states.at(-1)).toBe('unavailable'))
  expect(fetchTile).toHaveBeenCalledTimes(1)
  layer.retry()
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  expect(fetchTile).toHaveBeenCalledTimes(2)
  expect(layer.hasAll([{ level: 12, row: 2050, col: 3100 }])).toBe(true)
})

it('evicts old textures while crossing the globe and releases every resident texture on unmount', async () => {
  vi.stubGlobal('fetch', async () => image())
  const dispose = vi.spyOn(THREE.Texture.prototype, 'dispose')
  for (let row = 0; row < 6; row++) {
    layer.update(
      true,
      Array.from({ length: 12 }, (_, col) => ({ level: 3, row, col })),
    )
    await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
    expect(scene.children[0]!.children.length).toBeLessThanOrEqual(32)
    expect(scene.children[0]!.children.filter((m) => m.visible)).toHaveLength(12)
  }
  expect(dispose).toHaveBeenCalled()
  const evicted = dispose.mock.calls.length
  const resident = scene.children[0]!.children.length
  layer.dispose()
  expect(dispose).toHaveBeenCalledTimes(evicted + resident)
})

it('keeps the same CTX request alive while zooming over identical tiles', async () => {
  const fetchTile = vi.fn(async () => image())
  vi.stubGlobal('fetch', fetchTile)
  layer.update(true, [tile])
  for (let i = 0; i < 20; i++) layer.update(true, [{ ...tile }])
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  expect(fetchTile).toHaveBeenCalledTimes(1)
  layer.update(false, [])
  expect(states.at(-1)).toBe('off')
})

it('reuses only cacheable imagery on a fresh scene and expires it', async () => {
  vi.stubGlobal(
    'Image',
    class {
      naturalWidth = 512
      naturalHeight = 512
      async decode() {}
    },
  )
  const now = vi.spyOn(Date, 'now').mockReturnValue(10000)
  const fetchTile = vi.fn(async () => {
    const response = image()
    response.headers.set('Cache-Control', 'max-age=60')
    return response
  })
  vi.stubGlobal('fetch', fetchTile)
  const targets = [{ level: 12, row: 1024, col: 314 }]
  layer.update(true, targets)
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  layer.dispose()
  layer = new CtxSurface(new THREE.Scene(), (state) => states.push(state))
  expect(layer.hasAll(targets)).toBe(true)
  layer.update(true, targets)
  expect(fetchTile).toHaveBeenCalledTimes(1)
  layer.dispose()
  now.mockReturnValue(71000)
  layer = new CtxSurface(new THREE.Scene(), (state) => states.push(state))
  expect(layer.hasAll(targets)).toBe(false)
})

it('warms only four tiles without painting them and hands a pending request to the live view', async () => {
  const pending: Array<{ signal: AbortSignal; finish: (response: Response) => void }> = []
  vi.stubGlobal(
    'fetch',
    (_: string, init: RequestInit) =>
      new Promise<Response>((finish) => {
        pending.push({ signal: init.signal!, finish })
      }),
  )
  const targets = Array.from({ length: 8 }, (_, col) => ({ level: 12, row: 1600, col }))
  layer.warm(targets)
  layer.warm(targets)
  expect(pending).toHaveLength(4)
  pending[0]!.finish(image())
  await vi.waitFor(() => expect(layer.hasAll(targets.slice(0, 1))).toBe(true))
  expect(scene.children[0]!.children.some((m) => m.visible)).toBe(false)
  expect(states).toEqual([])
  layer.update(true, targets.slice(0, 2))
  expect(pending[1]!.signal.aborted).toBe(false)
  expect(pending[2]!.signal.aborted).toBe(true)
  pending.slice(1).forEach((p) => p.finish(image()))
  await vi.waitFor(() => expect(states.at(-1)).toBe('ready'))
  expect(pending).toHaveLength(4)
})

it('skips speculative loading when saving data, paused or on slow connections', () => {
  const fetchTile = vi.fn(async () => image())
  vi.stubGlobal('fetch', fetchTile)
  for (const connection of [{ saveData: true }, { effectiveType: '2g' }]) {
    vi.stubGlobal('navigator', { onLine: true, connection })
    layer.warm([tile])
  }
  vi.stubGlobal('navigator', { onLine: true })
  layer.setPaused(true)
  layer.warm([tile])
  expect(fetchTile).not.toHaveBeenCalled()
})
