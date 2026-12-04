import { describe, expect, it } from 'vitest'
import { globeScales, scaleAt, scaleDistance } from './globeScales'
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
})
