import { describe, expect, it } from 'vitest'
import {
  catalogCellDistance,
  formatGlobeSnapshot,
  globeScales,
  globeShareUrl,
  groundScale,
  parseGlobeSnapshot,
  scaleAt,
  scaleDistance,
} from './globeScales'
import { nativeZoomDistance } from './ctxTiles'

describe('globe share links', () => {
  const hash = '#/?view=0.00000,5.54120,6.7314560&focus=ls_2369'
  it('shares the Android view on the public site', () => {
    const link = globeShareUrl(hash, 'https://localhost/', true)
    expect(link).toBe('https://alanspace.cn/mars/' + hash)
    const query = new URLSearchParams(new URL(link).hash.slice(3))
    expect(query.get('focus')).toBe('ls_2369')
    expect(parseGlobeSnapshot(query.get('view'))).toEqual({
      longitude: 0,
      latitude: 5.5412,
      distance: 6.731456,
    })
  })
  it('preserves layers and filters without leaking the local origin', () => {
    const route = hash + '&points=off&ctx=off&q=%E7%81%AB'
    expect(globeShareUrl(route, 'http://127.0.0.1:5174/', false)).toBe(
      'https://alanspace.cn/mars/' + route,
    )
    expect(globeShareUrl(route, 'https://example.org/maps/', false)).toBe(
      'https://example.org/maps/' + route,
    )
  })
})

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
