import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import * as THREE from 'three'
import { CtxSurface } from './ctxSurface'
import { lonLatToCartesian } from './marsCoordinates'

let scene: THREE.Scene
let layer: CtxSurface
let states: string[]
const tile = { level: 2, row: 0, col: 2 }
const image = () =>
  new Response(new Blob(['fixture'], { type: 'image/png' }), {
    headers: { 'content-type': 'image/png' },
  })

beforeEach(() => {
  vi.stubGlobal('window', { setTimeout, clearTimeout })
  vi.stubGlobal(
    'Image',
    class {
      async decode() {}
    },
  )
  scene = new THREE.Scene()
  states = []
  layer = new CtxSurface(scene, (state) => states.push(state))
})
afterEach(() => {
  layer.dispose()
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
