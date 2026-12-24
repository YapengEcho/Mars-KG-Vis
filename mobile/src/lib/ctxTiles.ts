import { MARS_RADIUS_KM, normalizeLongitude, type MarsCoordinate } from './marsCoordinates'

// ArcGIS CTX1 tileInfo: GCS_Mars_2000_Sphere, origin (-180, 90), 512px tiles.
// Level 12 is about 5 m/px at the equator, the native sampling of Murray Lab V01.
export const CTX_SERVICE = 'https://astro.arcgis.com/arcgis/rest/services/OnMars/CTX1/MapServer'
export const GLOBE_RADIUS = 2
export const GLOBE_FOV = 43
export const CTX_START_DISTANCE = 3.55
const CAMERA_FLOOR = 3.25
const MAX_LEVEL = 12
const MAX_VIEW_TILES = 20
const TILE_PIXELS = 512
const COVERAGE_LAT = 88
const rad = Math.PI / 180
const halfFovTan = Math.tan((GLOBE_FOV * rad) / 2)

export interface CtxTile {
  level: number
  row: number
  col: number
}

export function ctxKey({ level, row, col }: CtxTile): string {
  return `${level}/${row}/${col}`
}

/** Preview ancestors are fallbacks if a detailed tile is missing. */
export function ctxPreviewLevels(targetLevel: number): number[] {
  return [...[2, 6, 9].filter((level) => level < targetLevel), targetLevel]
}

export function ctxAncestor(tile: CtxTile, level: number): CtxTile {
  const divisor = 2 ** (tile.level - level)
  return { level, row: Math.floor(tile.row / divisor), col: Math.floor(tile.col / divisor) }
}

/** North–south spacing on the CTX service's Mars 2000 sphere, in metres per pixel. */
export function ctxResolutionMeters(level: number): number {
  return (Math.PI * MARS_RADIUS_KM * 1000) / (TILE_PIXELS * 2 ** level)
}

export function ctxBounds({ level, row, col }: CtxTile) {
  const span = 180 / 2 ** level
  const west = -180 + col * span
  const north = 90 - row * span
  return { west, north, east: west + span, south: north - span }
}

export function globeView(distance: number) {
  // OrbitControls dolly remains exponential. Once near the ground, narrow the
  // render camera's field of view to keep the sphere and its overlays in focus.
  const scale = Math.min(1, distance / CAMERA_FLOOR)
  const tangent = halfFovTan * scale
  return {
    distance: Math.max(CAMERA_FLOOR, distance),
    fov: (2 * Math.atan(tangent)) / rad,
    tangent,
    scale,
  }
}

// OrbitControls rotates by 2π per viewport height. Match the projected
// ground motion at the center, even after the camera switches to optical zoom.
export function dragSpeed(distance: number) {
  const view = globeView(distance)
  return Math.min(0.6, ((view.distance - GLOBE_RADIUS) * view.tangent) / (Math.PI * GLOBE_RADIUS))
}

export function nativeZoomDistance(height: number): number {
  const angularPixel = (180 / (2 ** MAX_LEVEL * TILE_PIXELS)) * rad
  return (
    (angularPixel * Math.max(1, height) * GLOBE_RADIUS * CAMERA_FLOOR) /
    (2 * (CAMERA_FLOOR - GLOBE_RADIUS) * halfFovTan)
  )
}

/** Visible cap bounding the camera's four corners. Longitude wraps at 180°. */
export function tilesInView(
  center: MarsCoordinate,
  distance: number,
  width: number,
  height: number,
): CtxTile[] {
  if (distance > CTX_START_DISTANCE || width < 1 || height < 1) return []
  const view = globeView(distance)
  const alpha = Math.atan(view.tangent * Math.hypot(1, width / height))
  const limbAngle = Math.asin(GLOBE_RADIUS / view.distance)
  const cap =
    alpha >= limbAngle
      ? Math.acos(GLOBE_RADIUS / view.distance)
      : Math.asin((view.distance / GLOBE_RADIUS) * Math.sin(alpha)) - alpha
  const lat = center.latitude
  const north = Math.min(COVERAGE_LAT, lat + cap / rad)
  const south = Math.max(-COVERAGE_LAT, lat - cap / rad)
  if (north <= south) return []
  const lonRadius =
    Math.abs(lat) + cap / rad >= 90
      ? 180
      : Math.asin(Math.min(1, Math.sin(cap) / Math.cos(lat * rad))) / rad
  const lon = normalizeLongitude(center.longitude)
  const degreesPerPixel =
    (2 * view.tangent * (view.distance - GLOBE_RADIUS)) / (GLOBE_RADIUS * height * rad)
  const nativeLevel = Math.round(Math.log2(180 / (TILE_PIXELS * degreesPerPixel)))
  for (let level = Math.min(MAX_LEVEL, Math.max(0, nativeLevel)); level >= 0; level--) {
    const rows = 2 ** level
    const cols = rows * 2
    const span = 180 / rows
    const firstRow = Math.max(0, Math.floor((90 - north) / span))
    const lastRow = Math.min(rows - 1, Math.ceil((90 - south) / span) - 1)
    const firstCol = Math.floor((lon - lonRadius + 180) / span)
    const lastCol = Math.min(firstCol + cols - 1, Math.ceil((lon + lonRadius + 180) / span) - 1)
    if ((lastCol - firstCol + 1) * (lastRow - firstRow + 1) > MAX_VIEW_TILES) continue
    const tiles: CtxTile[] = []
    for (let row = firstRow; row <= lastRow; row++) {
      for (let col = firstCol; col <= lastCol; col++) {
        tiles.push({ level, row, col: ((col % cols) + cols) % cols })
      }
    }
    const distanceToCenter = (tile: CtxTile) => {
      const bounds = ctxBounds(tile)
      return Math.hypot(
        normalizeLongitude(bounds.west + span / 2 - lon) * Math.cos(lat * rad),
        bounds.north - span / 2 - lat,
      )
    }
    return tiles.sort((a, b) => distanceToCenter(a) - distanceToCenter(b))
  }
  return []
}

export const CTX_LATITUDE_LIMIT = COVERAGE_LAT
