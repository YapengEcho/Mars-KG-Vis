import type { MarsCoordinate } from './marsCoordinates'

export const catalogCellSize = 10
export const catalogColumns = 360 / catalogCellSize
export const catalogRows = 180 / catalogCellSize

export function parseCatalogCell(value: unknown): number | null {
  if (typeof value !== 'string' || !/^\d{1,3}$/.test(value)) return null
  const index = Number(value)
  return index < catalogColumns * catalogRows ? index : null
}

export function catalogCellAt({ longitude, latitude }: MarsCoordinate): number {
  const x = Math.min(catalogColumns - 1, Math.floor((longitude + 180) / catalogCellSize))
  const y =
    catalogRows - 1 - Math.min(catalogRows - 1, Math.floor((latitude + 90) / catalogCellSize))
  return y * catalogColumns + x
}

export function catalogCellBounds(index: number) {
  const west = (index % catalogColumns) * catalogCellSize - 180
  const north = 90 - Math.floor(index / catalogColumns) * catalogCellSize
  return { west, south: north - catalogCellSize, east: west + catalogCellSize, north }
}

export function formatCatalogCell(index: number): string {
  const { west, south, east, north } = catalogCellBounds(index)
  const label = (value: number, negative: string, positive: string) =>
    value === 0 ? '0°' : `${Math.abs(value)}°${value < 0 ? negative : positive}`
  return `${label(west, 'W', 'E')}–${label(east, 'W', 'E')} · ${label(south, 'S', 'N')}–${label(north, 'S', 'N')}`
}
