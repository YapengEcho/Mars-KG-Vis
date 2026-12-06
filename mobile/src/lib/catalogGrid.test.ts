import { describe, expect, it } from 'vitest'
import { catalogCellAt, catalogCellBounds, parseCatalogCell } from './catalogGrid'

describe('catalog grid links', () => {
  it('uses the same cell as the chart across bin edges and the two poles', () => {
    const point = { longitude: -81.9559, latitude: -4.9237 }
    expect(catalogCellBounds(catalogCellAt(point))).toEqual({
      west: -90,
      east: -80,
      south: -10,
      north: 0,
    })
    expect(catalogCellAt({ ...point, longitude: -80 })).toBe(catalogCellAt(point) + 1)
    expect(catalogCellAt({ ...point, latitude: 0 })).toBe(catalogCellAt(point) - 36)
    expect(catalogCellAt({ longitude: -180, latitude: 90 })).toBe(0)
    expect(catalogCellAt({ longitude: 180, latitude: -90 })).toBe(647)
  })

  it('accepts cells at both ends and rejects malformed links', () => {
    expect(parseCatalogCell('0')).toBe(0)
    expect(parseCatalogCell('647')).toBe(647)
    for (const value of ['648', '-1', '', '1.2', ['0', '1'], null]) {
      expect(parseCatalogCell(value)).toBeNull()
    }
  })
})
