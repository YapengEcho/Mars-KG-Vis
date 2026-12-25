import { CTX_START_DISTANCE, GLOBE_RADIUS, globeView, nativeZoomDistance } from './ctxTiles'
import { isMarsCoordinate, MARS_RADIUS_KM, type MarsCoordinate } from './marsCoordinates'

export const globeScales = [
  { id: 'global', label: '全球' },
  { id: 'region', label: '区域' },
  { id: 'landform', label: '地貌' },
  { id: 'detail', label: '细节' },
] as const

export type GlobeScale = (typeof globeScales)[number]['id']
export const maxGlobeDistance = 8.5

export interface GlobeSnapshot extends MarsCoordinate {
  distance: number
}

export function globeShareUrl(href: string, current: string, native: boolean): string {
  const url = new URL(href, current)
  // Capacitor 的本机地址只能在当前设备内打开。
  if (native || ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)) {
    return 'https://alanspace.cn/mars/' + url.hash
  }
  return url.href
}

export function parseGlobeSnapshot(value: unknown): GlobeSnapshot | null {
  if (typeof value !== 'string') return null
  const parts = value.split(',')
  if (parts.length !== 3 || parts.some((part) => !part.trim())) return null
  const [longitude, latitude, distance] = parts.map(Number)
  const snapshot = { longitude, latitude, distance }
  return isMarsCoordinate(snapshot) && distance > 0 && distance <= maxGlobeDistance
    ? snapshot
    : null
}

export function formatGlobeSnapshot({ longitude, latitude, distance }: GlobeSnapshot): string {
  return [longitude.toFixed(5), latitude.toFixed(5), distance.toFixed(7)].join(',')
}

export function catalogCellDistance(width: number, height: number, size: number): number {
  const floor = globeView(0).distance
  const { tangent } = globeView(floor)
  // Fit an enclosing circle around the cell, with room for the map controls.
  const angle = ((size / Math.SQRT2) * Math.PI) / 180
  const span = GLOBE_RADIUS * Math.sin(angle)
  const depth = GLOBE_RADIUS * Math.cos(angle)
  const usableTangent = 0.8 * Math.min(1, width / height) * tangent
  if (!usableTangent) return maxGlobeDistance
  const farDistance = span / usableTangent + depth
  return farDistance >= floor ? farDistance : (floor * span) / ((floor - depth) * usableTangent)
}

export function groundScale(distance: number, height: number) {
  const view = globeView(distance)
  const metersPerPixel =
    (2 * view.tangent * (view.distance - GLOBE_RADIUS) * MARS_RADIUS_KM * 1000) /
    (GLOBE_RADIUS * height)
  const limit = metersPerPixel * 90
  const magnitude = 10 ** Math.floor(Math.log10(limit))
  const meters = (limit >= 5 * magnitude ? 5 : limit >= 2 * magnitude ? 2 : 1) * magnitude
  const label = meters >= 1000 ? `${meters / 1000} km` : `${meters} m`
  return { label, width: Math.round(meters / metersPerPixel) }
}

// Anchor shortcuts to the pixel size on this viewport. Wheel and pinch zoom
// continuously between them. One tile level doubles the linear resolution.
export function scaleDistance(scale: GlobeScale, height: number, overview: number): number {
  if (scale === 'global') return overview
  const native = nativeZoomDistance(height)
  const factor = { region: 256, landform: 8, detail: 1 }[scale]
  return Math.min(CTX_START_DISTANCE * 0.9, native * factor)
}

export function scaleAt(distance: number, height: number): GlobeScale {
  if (distance > CTX_START_DISTANCE) return 'global'
  const factor = distance / nativeZoomDistance(height)
  if (factor > Math.sqrt(256 * 8)) return 'region'
  return factor > Math.sqrt(8) ? 'landform' : 'detail'
}
