import { describe, expect, it } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import CatalogStatisticsView from './CatalogStatisticsView.vue'

const routes = [
  { path: '/statistics', component: CatalogStatisticsView },
  { path: '/', component: { template: '<p>explore</p>' } },
]

async function render(path = '/statistics'): Promise<string> {
  const router = createRouter({ history: createMemoryHistory(), routes })
  const app = createSSRApp({ template: '<RouterView />' })
  app.use(router)
  await router.push(path)
  await router.isReady()
  return renderToString(app)
}

function text(html: string): string {
  return html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim()
}

describe('catalogue statistics match the eight public reference records', () => {
  it('summarises eight records with 595.6 km² total area', async () => {
    const content = text(await render())
    expect(content).toContain('公开样例')
    expect(content).toContain('当前记录 8')
    expect(content).toContain('595.6')
    expect(content).toContain('74.4')
  })

  it('splits the ring chart into four equal 25.0% sectors', async () => {
    const content = text(await render())
    for (const name of ['滑移型 SL', '滑塌型 SP', '流动型 FL', '复合型 CL']) expect(content).toContain(name)
    expect(content.match(/25\.0%/g)).toHaveLength(4)
    expect(content).toContain('全部记录')
  })

  it('puts all eight records in the 30°S–0° latitude band', async () => {
    const content = text(await render())
    expect(content).toContain('纬度分布')
    // 从 90°S 到 90°N 的六带计数，只有「30°S –0°」一带有 8 条。
    expect(content).toContain('0 0 8 0 0 0')
    expect(content).toContain('90°S –60°S')
    expect(content).toContain('60°N –90°N')
  })

  it('reports the busiest 10° cell as four records west of 80°W', async () => {
    const content = text(await render())
    expect(content).toContain('每个 10° × 10° 网格内的编目点数')
    expect(content).toContain('90°W–80°W · 10°S–0°')
    expect(content).toContain('4 条')
    expect(content).toContain('条 / 格')
  })

  it('draws the area curve with the 20.54 km² threshold at half the sample', async () => {
    const content = text(await render())
    expect(content).toContain('面积累计分布')
    expect(content).toContain('面积 km² · 对数刻度')
    expect(content).toContain('20.54 km²')
    expect(content).toContain('4 / 8 条')
    expect(content).toContain('50%')
  })
})
