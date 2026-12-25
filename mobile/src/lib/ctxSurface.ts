import * as THREE from 'three'
import {
  CTX_LATITUDE_LIMIT,
  CTX_SERVICE,
  GLOBE_RADIUS,
  ctxAncestor,
  ctxBounds,
  ctxKey,
  ctxPreviewLevels,
  type CtxTile,
} from './ctxTiles'

export type CtxState = 'off' | 'loading' | 'ready' | 'partial' | 'unavailable' | 'outside'
const MAX_REQUESTS = 4
const MAX_CACHED = 32
// Keep at most 12 decoded 512px images across route changes (~12 MiB).
// GPU textures still belong to one scene and are disposed on unmount.
const recent = new Map<string, { image: HTMLImageElement; until: number }>()
function recentImage(key: string) {
  const entry = recent.get(key)
  if (entry && entry.until > Date.now()) return entry.image
  recent.delete(key)
}
function remember(key: string, response: Response, image: HTMLImageElement) {
  const policy = response.headers.get('cache-control') ?? ''
  const seconds = Number(policy.match(/(?:^|,)\s*max-age=(\d+)/i)?.[1] ?? 0)
  if (
    !seconds ||
    /no-cache|no-store|private/i.test(policy) ||
    image.naturalWidth !== 512 ||
    image.naturalHeight !== 512
  )
    return
  const remaining = seconds - Number(response.headers.get('age') ?? 0)
  if (!(remaining > 0)) return
  recent.delete(key)
  recent.set(key, { image, until: Date.now() + Math.min(300, remaining) * 1000 })
  if (recent.size > 12) recent.delete(recent.keys().next().value!)
}
const deg = THREE.MathUtils.degToRad
type TileMesh = THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>

function tileMesh(tile: CtxTile, image: HTMLImageElement): TileMesh {
  const b = ctxBounds(tile)
  const span = b.east - b.west
  const north = Math.min(CTX_LATITUDE_LIMIT, b.north)
  const south = Math.max(-CTX_LATITUDE_LIMIT, b.south)
  const geometry = new THREE.SphereGeometry(
    GLOBE_RADIUS + 0.001,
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
  private cache = new Map<string, { tile: CtxTile; mesh: TileMesh }>()
  private requests = new Map<string, AbortController>()
  private errors = new Map<string, 'tile' | 'network'>()
  private targets: CtxTile[] = []
  private eligible = new Set<string>()
  private warming = new Set<string>()
  private enabled = false
  private disposed = false
  private paused = false
  private offline = navigator.onLine === false
  private state: CtxState = 'off'
  private centerLevel: number | null = null
  private report: (state: CtxState, centerLevel: number | null) => void

  constructor(
    scene: THREE.Scene,
    report: (state: CtxState, centerLevel: number | null) => void,
    private readonly invalidate?: () => void,
  ) {
    this.report = report
    scene.add(this.group)
    window.addEventListener('offline', this.onConnectionChange)
    window.addEventListener('online', this.onConnectionChange)
  }

  private onConnectionChange = () => {
    this.offline = navigator.onLine === false
    if (this.offline) {
      for (const request of this.requests.values()) request.abort()
    } else {
      this.errors.clear()
    }
    this.refresh()
  }

  setPaused(paused: boolean) {
    if (this.disposed || this.paused === paused) return
    this.paused = paused
    if (paused) {
      for (const request of this.requests.values()) request.abort()
    } else {
      this.refresh()
    }
  }

  // Only an explicit location or scale gesture can warm a global view.
  // Use the same request slots as normal display, without changing imagery status.
  warm(tiles: CtxTile[]) {
    const connection = (
      navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }
    ).connection
    if (
      this.disposed ||
      this.enabled ||
      this.offline ||
      this.paused ||
      connection?.saveData ||
      ['slow-2g', '2g'].includes(connection?.effectiveType ?? '')
    )
      return
    const targets = tiles.slice(0, MAX_REQUESTS)
    const keys = new Set(targets.map(ctxKey))
    for (const key of this.warming) if (!keys.has(key)) this.requests.get(key)?.abort()
    this.warming = keys
    for (const tile of targets) {
      const key = ctxKey(tile)
      if (this.requests.size >= MAX_REQUESTS) break
      if (!this.requests.has(key) && !this.cache.has(key) && !recentImage(key))
        void this.load(key, tile)
    }
  }

  cancelWarm() {
    for (const key of this.warming) this.requests.get(key)?.abort()
    this.warming.clear()
  }

  update(active: boolean, tiles: CtxTile[]) {
    if (this.disposed) return
    // Stable tile order means the same center priority and coverage during a pinch.
    if (
      this.enabled === active &&
      (!active ||
        (tiles.length === this.targets.length &&
          tiles.every((tile, i) => ctxKey(tile) === ctxKey(this.targets[i]!))))
    )
      return
    this.warming.clear()
    this.enabled = active
    this.targets = active ? tiles : []
    for (const tile of this.targets) {
      const key = ctxKey(tile)
      if (this.cache.has(key) || this.requests.has(key)) continue
      const image = recentImage(key)
      if (image) {
        const mesh = tileMesh(tile, image)
        this.group.add(mesh)
        this.cache.set(key, { tile, mesh })
      }
    }
    this.eligible.clear()
    for (const tile of this.targets) {
      for (const level of ctxPreviewLevels(tile.level)) {
        this.eligible.add(ctxKey(ctxAncestor(tile, level)))
      }
    }
    for (const [key, request] of this.requests) if (!this.eligible.has(key)) request.abort()
    for (const key of this.errors.keys()) if (!this.eligible.has(key)) this.errors.delete(key)
    this.refresh()
  }

  hasAll(tiles: CtxTile[]) {
    return (
      tiles.length > 0 &&
      tiles.every((tile) => this.cache.has(ctxKey(tile)) || recentImage(ctxKey(tile)))
    )
  }

  retry() {
    this.errors.clear()
    this.refresh()
  }

  private refresh() {
    if (this.disposed || this.paused) return
    const visible = new Set<string>()
    const pending = new Map<string, CtxTile>()
    const incomplete = new Set<string>()
    let centerLevel: number | null = null
    let ready = 0
    for (const tile of this.targets) {
      let bestLevel = -1
      for (let level = tile.level; level >= 0; level--) {
        const key = ctxKey(ctxAncestor(tile, level))
        if (this.cache.has(key)) {
          visible.add(key)
          bestLevel = level
          break
        }
      }
      if (tile === this.targets[0] && bestLevel >= 0) centerLevel = bestLevel
      if (bestLevel === tile.level) {
        ready++
        continue
      }
      incomplete.add(ctxKey(tile))
      // Request the exact footprint first. Retain already decoded parents while
      // it loads, and fall back to the closest parent only for a missing tile.
      for (const level of ctxPreviewLevels(tile.level).reverse()) {
        if (level <= bestLevel) continue
        const candidate = ctxAncestor(tile, level)
        const key = ctxKey(candidate)
        const error = this.errors.get(key)
        // A missing image can have valid children. A failed connection or a
        // timed-out host should wait for retry instead of timing out at each LOD.
        if (error === 'network') break
        if (error === 'tile') continue
        pending.set(key, candidate)
        break
      }
    }
    for (const [key, tile] of pending) {
      if (this.offline || this.requests.size >= MAX_REQUESTS) break
      if (!this.requests.has(key)) void this.load(key, tile)
    }
    // Zooming back out may ask for a level that the previous refinement skipped.
    // Keep its on-screen children until the newly requested parent is present.
    const targetLevel = this.targets[0]?.level
    if (targetLevel !== undefined && incomplete.size) {
      for (const [key, { tile, mesh }] of this.cache) {
        if (visible.size >= MAX_CACHED) break
        if (
          mesh.visible &&
          tile.level > targetLevel &&
          incomplete.has(ctxKey(ctxAncestor(tile, targetLevel)))
        )
          visible.add(key)
      }
    }
    for (const [key, { mesh }] of this.cache) mesh.visible = visible.has(key)
    for (const key of visible) {
      const entry = this.cache.get(key)!
      this.cache.delete(key)
      this.cache.set(key, entry)
    }
    for (const [key, { mesh }] of this.cache) {
      if (this.cache.size <= MAX_CACHED) break
      if (!mesh.visible) {
        this.cache.delete(key)
        disposeMesh(mesh)
      }
    }
    // A non-central tile can arrive without changing the loading indicator.
    this.invalidate?.()
    let next: CtxState
    if (!this.enabled) next = 'off'
    else if (!this.targets.length) next = 'outside'
    else if (ready === this.targets.length) next = 'ready'
    else if (this.offline || (!this.requests.size && this.errors.size))
      next = visible.size ? 'partial' : 'unavailable'
    else next = 'loading'
    if (this.state !== next || this.centerLevel !== centerLevel) {
      this.state = next
      this.centerLevel = centerLevel
      this.report(next, centerLevel)
    }
  }

  private async load(key: string, tile: CtxTile) {
    const controller = new AbortController()
    this.requests.set(key, controller)
    let timedOut = false
    const timer = window.setTimeout(() => {
      if (controller.signal.aborted) return
      timedOut = true
      controller.abort()
    }, 12000)
    let objectUrl: string | undefined
    let failure: 'tile' | 'network' = 'network'
    try {
      const response = await fetch(`${CTX_SERVICE}/tile/${key}`, {
        signal: controller.signal,
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
      })
      if (controller.signal.aborted) return
      if (response.status === 429 || response.status >= 500)
        throw new Error('CTX service unavailable')
      failure = 'tile'
      if (!response.ok || !response.headers.get('content-type')?.startsWith('image/'))
        throw new Error('Invalid CTX tile')
      const blob = await response.blob()
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      const image = new Image()
      image.src = objectUrl
      await image.decode()
      if (
        !controller.signal.aborted &&
        !this.disposed &&
        (this.eligible.has(key) || this.warming.has(key))
      ) {
        const mesh = tileMesh(tile, image)
        remember(key, response, image)
        this.group.add(mesh)
        this.cache.set(key, { tile, mesh })
      }
    } catch {
      if ((!controller.signal.aborted || timedOut) && !this.disposed && this.eligible.has(key))
        this.errors.set(key, timedOut ? 'network' : failure)
    } finally {
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      window.clearTimeout(timer)
      this.requests.delete(key)
      this.warming.delete(key)
      this.refresh()
    }
  }

  dispose() {
    this.disposed = true
    window.removeEventListener('offline', this.onConnectionChange)
    window.removeEventListener('online', this.onConnectionChange)
    for (const request of this.requests.values()) request.abort()
    for (const { mesh } of this.cache.values()) disposeMesh(mesh)
    this.cache.clear()
    this.group.removeFromParent()
  }
}
