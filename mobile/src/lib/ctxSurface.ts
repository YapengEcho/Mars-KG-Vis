import * as THREE from 'three'
import {
  CTX_LATITUDE_LIMIT,
  CTX_SERVICE,
  GLOBE_RADIUS,
  ctxBounds,
  ctxKey,
  type CtxTile,
} from './ctxTiles'

export type CtxState = 'off' | 'loading' | 'ready' | 'partial' | 'unavailable' | 'outside'
const MAX_REQUESTS = 4
const MAX_CACHED = 32
const deg = THREE.MathUtils.degToRad
type TileMesh = THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>

function tileMesh(tile: CtxTile, image: HTMLImageElement): TileMesh {
  const b = ctxBounds(tile)
  const span = b.east - b.west
  const north = Math.min(CTX_LATITUDE_LIMIT, b.north)
  const south = Math.max(-CTX_LATITUDE_LIMIT, b.south)
  const geometry = new THREE.SphereGeometry(
    GLOBE_RADIUS + 0.0006,
    Math.max(3, Math.ceil(span / 2)),
    Math.max(2, Math.ceil((north - south) / 2)),
    deg(b.west + 90),
    deg(span),
    deg(90 - north),
    deg(north - south),
  )
  // Clip polar rows at ±88° without stretching the image to the pole.
  if (north !== b.north || south !== b.south) {
    const uv = geometry.getAttribute('uv')
    for (let i = 0; i < uv.count; i++)
      uv.setY(i, (south - b.south + uv.getY(i) * (north - south)) / span)
  }
  const map = new THREE.Texture(image)
  map.colorSpace = THREE.SRGBColorSpace
  map.needsUpdate = true
  const mesh = new THREE.Mesh(
    geometry,
    new THREE.MeshBasicMaterial({
      map,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
    }),
  )
  mesh.renderOrder = 1 + tile.level
  return mesh
}

function disposeMesh(mesh: TileMesh) {
  mesh.removeFromParent()
  mesh.geometry.dispose()
  mesh.material.map?.dispose()
  mesh.material.dispose()
}

/** A bounded, ephemeral tile cache. Unloaded areas keep the globe's base map. */
export class CtxSurface {
  private group = new THREE.Group()
  private cache = new Map<string, TileMesh>()
  private requests = new Map<string, AbortController>()
  private errors = new Set<string>()
  private wanted = new Map<string, CtxTile>()
  private enabled = false
  private disposed = false
  private state: CtxState = 'off'
  private report: (state: CtxState) => void

  constructor(scene: THREE.Scene, report: (state: CtxState) => void) {
    this.report = report
    scene.add(this.group)
  }

  update(active: boolean, tiles: CtxTile[]) {
    if (this.disposed) return
    this.enabled = active
    this.wanted = new Map(tiles.map((tile) => [ctxKey(tile), tile]))
    for (const [key, request] of this.requests) if (!this.wanted.has(key)) request.abort()
    for (const key of this.errors) if (!this.wanted.has(key)) this.errors.delete(key)
    this.refresh()
  }

  retry() {
    this.errors.clear()
    this.refresh()
  }

  private refresh() {
    if (this.disposed) return
    const visible = new Set<string>()
    let ready = 0
    for (const [key, tile] of this.wanted) {
      if (this.cache.has(key)) {
        ready++
        visible.add(key)
        continue
      }
      // Keep the closest resident parent visible while its children arrive.
      let { level, row, col } = tile
      while (level > 0) {
        level--
        row = Math.floor(row / 2)
        col = Math.floor(col / 2)
        const parent = ctxKey({ level, row, col })
        if (this.cache.has(parent)) {
          visible.add(parent)
          break
        }
      }
      if (this.requests.size < MAX_REQUESTS && !this.requests.has(key) && !this.errors.has(key))
        void this.load(key, tile)
    }
    for (const [key, mesh] of this.cache) mesh.visible = visible.has(key)
    for (const key of visible) {
      const mesh = this.cache.get(key)!
      this.cache.delete(key)
      this.cache.set(key, mesh)
    }
    for (const [key, mesh] of this.cache) {
      if (this.cache.size <= MAX_CACHED) break
      if (!mesh.visible) {
        this.cache.delete(key)
        disposeMesh(mesh)
      }
    }
    let next: CtxState
    if (!this.enabled) next = 'off'
    else if (!this.wanted.size) next = 'outside'
    else if (ready === this.wanted.size) next = 'ready'
    else if (!this.requests.size && this.errors.size)
      next = visible.size ? 'partial' : 'unavailable'
    else next = 'loading'
    if (this.state !== next) {
      this.state = next
      this.report(next)
    }
  }

  private async load(key: string, tile: CtxTile) {
    const controller = new AbortController()
    this.requests.set(key, controller)
    let timedOut = false
    const timer = window.setTimeout(() => {
      timedOut = true
      controller.abort()
    }, 12000)
    let objectUrl: string | undefined
    try {
      const response = await fetch(`${CTX_SERVICE}/tile/${key}`, {
        signal: controller.signal,
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
      })
      if (!response.ok || !response.headers.get('content-type')?.startsWith('image/'))
        throw new Error('Invalid CTX tile')
      objectUrl = URL.createObjectURL(await response.blob())
      const image = new Image()
      image.src = objectUrl
      await image.decode()
      if (!controller.signal.aborted && !this.disposed && this.wanted.has(key)) {
        const mesh = tileMesh(tile, image)
        this.group.add(mesh)
        this.cache.set(key, mesh)
      }
    } catch {
      if ((!controller.signal.aborted || timedOut) && !this.disposed && this.wanted.has(key))
        this.errors.add(key)
    } finally {
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      window.clearTimeout(timer)
      this.requests.delete(key)
      this.refresh()
    }
  }

  dispose() {
    this.disposed = true
    for (const request of this.requests.values()) request.abort()
    for (const mesh of this.cache.values()) disposeMesh(mesh)
    this.cache.clear()
    this.group.removeFromParent()
  }
}
