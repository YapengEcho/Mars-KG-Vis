import { CTX_START_DISTANCE, nativeZoomDistance } from './ctxTiles'

export const globeScales = [
  { id: 'global', label: '全球' },
  { id: 'region', label: '区域' },
  { id: 'landform', label: '地貌' },
  { id: 'detail', label: '细节' },
] as const

export type GlobeScale = (typeof globeScales)[number]['id']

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
