import { describe, expect, it } from 'vitest'
import {
  ctxAncestor,
  ctxBounds,
  ctxKey,
  ctxPreviewLevels,
  ctxResolutionMeters,
  globeView,
  dragSpeed,
  nativeZoomDistance,
  tilesInView,
} from './ctxTiles'

describe('CTX geographic pyramid', () => {
  it('refines the same footprint from regional imagery to native CTX sampling', () => {
    const tile = { level: 12, row: 2159, col: 2231 }
    expect(ctxPreviewLevels(12).map((level) => ctxKey(ctxAncestor(tile, level)))).toEqual([
      '2/2/2',
      '6/33/34',
      '9/269/278',
      '12/2159/2231',
    ])
    expect(ctxPreviewLevels(0)).toEqual([0])
    expect(ctxPreviewLevels(6)).toEqual([2, 6])
    expect(ctxPreviewLevels(8)).toEqual([2, 6, 8])
    expect(ctxResolutionMeters(12)).toBeCloseTo(5.09, 2)
    expect(ctxResolutionMeters(11)).toBe(2 * ctxResolutionMeters(12))
  })

  it('matches a real V01 tile in the western and southern hemispheres', () => {
    const tile = { level: 10, row: 539, col: 557 }
    const box = ctxBounds(tile)
    expect(ctxKey(tile)).toBe('10/539/557')
    expect(box.west).toBeLessThan(-81.95)
    expect(box.east).toBeGreaterThan(-81.95)
    expect(box.south).toBeLessThan(-4.92)
    expect(box.north).toBeGreaterThan(-4.92)
    expect(ctxBounds({ level: 0, row: 0, col: 0 })).toEqual({
      west: -180,
      east: 0,
      north: 90,
      south: -90,
    })
  })

  it('leaves a global view and polar close-ups on the original base map', () => {
    expect(tilesInView({ longitude: 0, latitude: 0 }, 6.7, 800, 500)).toEqual([])
    for (const latitude of [-89.9, 89.9]) {
      expect(tilesInView({ longitude: 0, latitude }, 0.01, 800, 500)).toEqual([])
    }
    expect(tilesInView({ longitude: 0, latitude: 0 }, 0.1, 0, 500)).toEqual([])
  })

  it('wraps the antimeridian in both directions without requesting duplicate tiles', () => {
    const west = tilesInView({ longitude: -180, latitude: -5 }, 0.035, 800, 500)
    const east = tilesInView({ longitude: 180, latitude: -5 }, 0.035, 800, 500)
    expect(west.map(ctxKey)).toEqual(east.map(ctxKey))
    expect(new Set(west.map(ctxKey)).size).toBe(west.length)
    expect(west.some((t) => t.col === 0)).toBe(true)
    expect(west.some((t) => t.col === 2 ** (t.level + 1) - 1)).toBe(true)
  })

  it('requests finer imagery on approach and bounds work on wide and polar views', () => {
    const center = { longitude: 84.2, latitude: -5.6 }
    const overview = tilesInView(center, 3.4, 800, 500)
    const near = tilesInView(center, nativeZoomDistance(500), 800, 500)
    expect(near[0]!.level).toBeGreaterThan(overview[0]!.level)
    expect(near[0]!.level).toBeLessThanOrEqual(12)
    const tileUnderCenter = near.some((tile) => {
      const b = ctxBounds(tile)
      return (
        b.west <= center.longitude &&
        center.longitude <= b.east &&
        b.south <= center.latitude &&
        center.latitude <= b.north
      )
    })
    expect(tileUnderCenter).toBe(true)
    for (const latitude of [-88, -85, 0, 85, 88]) {
      for (const distance of [0.008, 0.18, 3.4]) {
        const tiles = tilesInView({ longitude: 180, latitude }, distance, 1800, 400)
        expect(tiles.length).toBeGreaterThan(0)
        expect(tiles.length).toBeLessThanOrEqual(20)
      }
    }
    expect(globeView(0.01).distance).toBeGreaterThan(2)
  })
})

it('keeps a small drag near 1:1 on the equator across optical zoom levels', () => {
  for (const distance of [6.73, 3.55, 0.25, 0.01, nativeZoomDistance(390)]) {
    const view = globeView(distance)
    const angle = (2 * Math.PI * dragSpeed(distance) * 10) / 390
    const projectedPixels =
      (390 * Math.sin(angle)) / ((view.distance - 2 * Math.cos(angle)) * view.tangent)
    expect(projectedPixels).toBeCloseTo(10, 1)
  }
})
