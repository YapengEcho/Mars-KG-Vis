import { describe, expect, it } from 'vitest'
import {
  catalogCellDistance,
  formatGlobeSnapshot,
  globeScales,
  groundScale,
  parseGlobeSnapshot,
  scaleAt,
  scaleDistance,
} from './globeScales'
import { nativeZoomDistance } from './ctxTiles'

describe('globe scale shortcuts', () => {
  it.each([300, 480, 900])('keeps every stop reachable at viewport height %s', (height) => {
    let last = Infinity
    for (const { id } of globeScales) {
      const distance = scaleDistance(id, height, 6.73)
      expect(distance).toBeLessThan(last)
      expect(scaleAt(distance, height)).toBe(id)
      last = distance
    }
    expect(last).toBe(nativeZoomDistance(height))
  })

  it('restores a shared view without rounding away a CTX pixel', () => {
    const snapshot = { longitude: -82.122833, latitude: -4.759444, distance: 0.00521 }
    expect(parseGlobeSnapshot(formatGlobeSnapshot(snapshot))).toEqual({
      longitude: -82.12283,
      latitude: -4.75944,
      distance: 0.00521,
    })
    expect(parseGlobeSnapshot('0,91,0.02')).toBeNull()
    expect(parseGlobeSnapshot(',,2')).toBeNull()
    expect(parseGlobeSnapshot('0,0,9')).toBeNull()
  })

  it('widens the fit on narrow views and shows a shorter real distance near the surface', () => {
    expect(catalogCellDistance(220, 500, 10)).toBeGreaterThan(catalogCellDistance(840, 500, 10))
    expect(groundScale(6.7, 500).label).toMatch(/km$/)
    expect(groundScale(nativeZoomDistance(500), 500).label).toMatch(/^\d+ m$/)
  })
})
