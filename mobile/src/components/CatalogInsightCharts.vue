<script setup lang="ts">
import { computed, ref, watch, watchEffect } from 'vue'
import { typeInfo, type Slide, type SlideType } from '../types'

const props = defineProps<{ records: readonly Slide[]; type: SlideType | '' }>()
const accent = computed(() => (props.type ? typeInfo[props.type].color : '#eea16c'))
const scope = computed(() => (props.type ? typeInfo[props.type].name : '全部类型'))
const countFormat = new Intl.NumberFormat('zh-CN')
const areaFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 4 })
const percentFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 })

const cellSize = 10
const columns = 360 / cellSize
const rows = 180 / cellSize
const cells = computed(() => {
  const counts = Array<number>(columns * rows).fill(0)
  for (const { longitude, latitude } of props.records) {
    if (
      !Number.isFinite(longitude) ||
      longitude < -180 ||
      longitude > 180 ||
      !Number.isFinite(latitude) ||
      latitude < -90 ||
      latitude > 90
    )
      continue
    const x = Math.min(columns - 1, Math.floor((longitude + 180) / cellSize))
    const y = rows - 1 - Math.min(rows - 1, Math.floor((latitude + 90) / cellSize))
    counts[y * columns + x] += 1
  }
  return counts
})
const peakIndex = computed(() =>
  cells.value.reduce((peak, count, index) => (count > cells.value[peak] ? index : peak), 0),
)
const peakCount = computed(() => cells.value[peakIndex.value])
const populated = computed(() =>
  cells.value.flatMap((count, index) => (count ? [{ count, index }] : [])),
)
const selectedCell = ref<number | null>(null)
const hoveredCell = ref<number | null>(null)
const activeCell = computed(() => hoveredCell.value ?? selectedCell.value ?? peakIndex.value)
const activeCount = computed(() => cells.value[activeCell.value])
function resetGrid() {
  selectedCell.value = null
  hoveredCell.value = null
}
watch(cells, resetGrid)

function directionLabel(value: number, negative: string, positive: string) {
  return value === 0 ? '0°' : `${Math.abs(value)}°${value < 0 ? negative : positive}`
}

function cellStyle(index: number) {
  return { gridColumn: (index % columns) + 1, gridRow: Math.floor(index / columns) + 1 }
}

const cellLabel = computed(() => {
  const west = (activeCell.value % columns) * cellSize - 180
  const north = 90 - Math.floor(activeCell.value / columns) * cellSize
  const longitude = [west, west + cellSize].map((value) => directionLabel(value, 'W', 'E'))
  const latitude = [north - cellSize, north].map((value) => directionLabel(value, 'S', 'N'))
  return `${longitude.join('–')} · ${latitude.join('–')}`
})

function pointerIndex(event: MouseEvent | PointerEvent) {
  const { left, top, width, height } = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const x = Math.min(
    columns - 1,
    Math.max(0, Math.floor(((event.clientX - left) / width) * columns)),
  )
  const y = Math.min(rows - 1, Math.max(0, Math.floor(((event.clientY - top) / height) * rows)))
  return y * columns + x
}

function hoverGrid(event: PointerEvent) {
  if (event.pointerType === 'mouse' || event.pointerType === 'pen') {
    hoveredCell.value = pointerIndex(event)
  }
}

function selectGrid(event: MouseEvent) {
  selectedCell.value = pointerIndex(event)
  hoveredCell.value = null
}

function moveGrid(event: KeyboardEvent) {
  const shifts: Record<string, readonly [number, number]> = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  }
  const shift = shifts[event.key]
  if (!shift) return
  event.preventDefault()
  const x = Math.min(columns - 1, Math.max(0, (activeCell.value % columns) + shift[0]))
  const y = Math.min(rows - 1, Math.max(0, Math.floor(activeCell.value / columns) + shift[1]))
  selectedCell.value = y * columns + x
  hoveredCell.value = null
}

function cellFill(count: number) {
  const opacity = 20 + (Math.log1p(count) / Math.log1p(peakCount.value)) * 80
  return { '--cell-strength': `${opacity}%` }
}

const areas = computed(() =>
  props.records
    .flatMap(({ areaKm2 }) =>
      areaKm2 !== null && Number.isFinite(areaKm2) && areaKm2 > 0 ? [areaKm2] : [],
    )
    .sort((a, b) => a - b),
)
const areaLog = computed(() => areas.value.map((area) => Math.log10(area)))
const largestAreaLog = Math.log10(Number.MAX_VALUE)
const areaFromLog = (log: number) => (log >= largestAreaLog ? Number.MAX_VALUE : 10 ** log)
const logRange = computed(() => {
  if (!areaLog.value.length) return [0, 1] as const
  const high = Math.min(
    largestAreaLog,
    Math.ceil(areaLog.value[areaLog.value.length - 1]),
  )
  const low = Math.max(
    Math.log10(Number.MIN_VALUE),
    Math.min(high - 1, Math.floor(areaLog.value[0])),
  )
  return [low, high] as const
})
const logThreshold = ref(0)
watch(
  areaLog,
  (values) => {
    logThreshold.value = values.length ? values[Math.floor((values.length - 1) / 2)] : 0
  },
  { immediate: true },
)
const threshold = computed(() => areaFromLog(logThreshold.value))
const thresholdCount = computed(() => {
  const values = areaLog.value
  let low = 0
  let high = values.length
  while (low < high) {
    const middle = Math.floor((low + high) / 2)
    if (values[middle] <= logThreshold.value) low = middle + 1
    else high = middle
  }
  return low
})
const thresholdPercent = computed(() =>
  areas.value.length ? (thresholdCount.value / areas.value.length) * 100 : 0,
)
const thresholdText = computed(
  () =>
    `${areaFormat.format(threshold.value)} 平方公里，${percentFormat.format(thresholdPercent.value)}%`,
)
const plotFraction = (log: number, range: readonly [number, number]) =>
  (log - range[0]) / (range[1] - range[0])
const areaTicks = computed(() => {
  const [low, high] = logRange.value
  const ticks = high - low >= 2 ? [low, Math.floor((low + high) / 2), high] : [low, high]
  return ticks.map((log) => ({
    label: areaFormat.format(areaFromLog(log)),
    position: 100 * plotFraction(log, logRange.value),
  }))
})

const canvas = ref<HTMLCanvasElement | null>(null)
const canvasSize = ref({ width: 0, height: 0 })
watch(canvas, (element, _, onCleanup) => {
  if (!element) return
  const observer = new ResizeObserver(([{ contentRect }]) => {
    canvasSize.value = { width: contentRect.width, height: contentRect.height }
  })
  observer.observe(element)
  onCleanup(() => observer.disconnect())
})

watchEffect(() => {
  const element = canvas.value
  const { width, height } = canvasSize.value
  const logs = areaLog.value
  const range = logRange.value
  const chosen = plotFraction(logThreshold.value, range)
  const percentile = thresholdPercent.value / 100
  const color = accent.value
  if (!element || width <= 0 || height <= 0 || !logs.length) return
  const ctx = element.getContext('2d')
  if (!ctx) return

  const scale = Math.min(2, window.devicePixelRatio || 1)
  const pixelWidth = Math.round(width * scale)
  const pixelHeight = Math.round(height * scale)
  if (element.width !== pixelWidth) element.width = pixelWidth
  if (element.height !== pixelHeight) element.height = pixelHeight
  ctx.setTransform(scale, 0, 0, scale, 0, 0)
  ctx.clearRect(0, 0, width, height)
  const bottom = height - 2
  const top = 3
  const y = (fraction: number) => bottom - (bottom - top) * fraction
  const x = (fraction: number) => 2 + (width - 4) * fraction
  const line = new Path2D()
  line.moveTo(x(0), bottom)
  for (let index = 0; index < logs.length; index++) {
    const px = x(plotFraction(logs[index], range))
    line.lineTo(px, y(index / logs.length))
    line.lineTo(px, y((index + 1) / logs.length))
  }
  line.lineTo(x(1), top)

  const fill = new Path2D(line)
  fill.lineTo(x(1), bottom)
  fill.closePath()
  const gradient = ctx.createLinearGradient(0, top, 0, bottom)
  gradient.addColorStop(0, `${color}4a`)
  gradient.addColorStop(1, `${color}08`)
  ctx.fillStyle = gradient
  ctx.fill(fill)
  ctx.strokeStyle = color
  ctx.lineWidth = 2
  ctx.lineJoin = 'round'
  ctx.stroke(line)

  const markerX = x(chosen)
  const markerY = y(percentile)
  ctx.strokeStyle = `${color}9c`
  ctx.lineWidth = 1
  ctx.setLineDash([4, 4])
  ctx.beginPath()
  ctx.moveTo(markerX, top)
  ctx.lineTo(markerX, bottom)
  ctx.stroke()
  ctx.setLineDash([])
  ctx.beginPath()
  ctx.arc(markerX, markerY, 4, 0, 2 * Math.PI)
  ctx.fillStyle = color
  ctx.fill()
})

function setThreshold(event: Event) {
  logThreshold.value = Number((event.currentTarget as HTMLInputElement).value)
}
</script>

<template>
  <div class="insight-grid" :style="{ '--insight-accent': accent }">
    <section class="insight-panel" aria-labelledby="catalog-grid-heading">
      <div class="insight-heading">
        <div>
          <h2 id="catalog-grid-heading">经纬网格分布</h2>
          <p>每个 10° × 10° 网格内的编目点数</p>
        </div>
        <span class="insight-scope">{{ scope }}</span>
      </div>

      <div v-if="peakCount" class="grid-chart">
        <div class="grid-latitude" aria-hidden="true">
          <span>90°N</span><span>0°</span><span>90°S</span>
        </div>
        <div
          class="map-grid"
          role="group"
          tabindex="0"
          data-testid="catalog-grid-map"
          aria-label="滑坡经纬网格分布。按方向键移动查看网格。"
          @pointermove="hoverGrid"
          @pointerleave="hoveredCell = null"
          @click="selectGrid"
          @keydown="moveGrid"
        >
          <div
            v-for="cell in populated"
            :key="cell.index"
            class="map-cell"
            aria-hidden="true"
            :style="{ ...cellStyle(cell.index), ...cellFill(cell.count) }"
          ></div>
          <div class="map-active" aria-hidden="true" :style="cellStyle(activeCell)"></div>
        </div>
        <div class="grid-longitude" aria-hidden="true">
          <span>180°W</span><span>90°W</span><span>0°</span><span>90°E</span><span>180°E</span>
        </div>
        <div class="grid-legend" title="对数色阶，标尺随筛选结果更新">
          <span>0</span>
          <span class="grid-gradient" aria-hidden="true"></span>
          <span>{{ countFormat.format(peakCount) }} 条 / 格</span>
        </div>
      </div>
      <p v-else class="insight-empty">当前筛选没有可绘制的坐标记录。</p>

      <div v-if="peakCount" class="insight-readout">
        <div aria-live="polite" data-testid="catalog-grid-readout">
          <span class="insight-coordinate">{{ cellLabel }}</span>
          <strong>{{ countFormat.format(activeCount) }} 条</strong>
        </div>
        <button class="insight-reset" type="button" @click="resetGrid">
          定位峰值
        </button>
      </div>
    </section>

    <section
      class="insight-panel"
      data-testid="catalog-area-curve"
      aria-labelledby="catalog-area-heading"
    >
      <div class="insight-heading">
        <div>
          <h2 id="catalog-area-heading">面积累计分布</h2>
          <p>有效面积中，不超过所选值的记录占比</p>
        </div>
        <span class="insight-scope">{{ scope }}</span>
      </div>

      <template v-if="areas.length">
        <div class="curve-chart">
          <div class="curve-y" aria-hidden="true">
            <span>100%</span><span>50%</span><span>0%</span>
          </div>
          <div class="curve-plot">
            <canvas ref="canvas" aria-hidden="true"></canvas>
          </div>
          <div class="curve-x" aria-hidden="true">
            <span
              v-for="(tick, index) in areaTicks"
              :key="tick.position"
              :class="{ 'first-tick': index === 0, 'last-tick': index === areaTicks.length - 1 }"
              :style="{ left: tick.position + '%' }"
              >{{ tick.label }}</span
            >
          </div>
          <p class="curve-axis-label">面积 km² · 对数刻度</p>
        </div>

        <div class="insight-readout area-readout">
          <label for="catalog-area-threshold">
            <span class="insight-coordinate">选择面积上限</span>
            <strong>{{ areaFormat.format(threshold) }} km²</strong>
          </label>
          <div aria-live="polite" data-testid="catalog-area-readout">
            <span class="insight-coordinate">
              {{ countFormat.format(thresholdCount) }} / {{ countFormat.format(areas.length) }} 条
            </span>
            <strong>{{ percentFormat.format(thresholdPercent) }}%</strong>
          </div>
        </div>
        <input
          id="catalog-area-threshold"
          data-testid="catalog-area-threshold"
          class="area-threshold"
          type="range"
          :min="logRange[0]"
          :max="logRange[1]"
          step="any"
          :value="logThreshold"
          :aria-valuetext="thresholdText"
          @input="setThreshold"
        />
      </template>
      <p v-else class="insight-empty">当前筛选没有可绘制的面积记录。</p>
    </section>
  </div>
</template>

<style scoped>
.insight-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr));
  gap: 16px;
  margin-top: 16px;
}
.insight-panel {
  --plot-bg: color-mix(in srgb, var(--bg) 62%, var(--surface));
  min-width: 0;
  padding: clamp(15px, 2.2vw, 22px);
  display: flex;
  flex-direction: column;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: linear-gradient(
    150deg,
    color-mix(in srgb, var(--insight-accent) 4%, var(--surface)),
    var(--surface) 60%
  );
}
.insight-heading,
.insight-readout {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.insight-heading h2 {
  font-size: 1.13rem;
}
.insight-heading p,
.insight-scope,
.insight-coordinate {
  color: var(--text-secondary);
  font-size: 0.75rem;
}
.insight-heading p {
  margin-top: 4px;
}
.insight-scope {
  padding-top: 0.2rem;
  white-space: nowrap;
}
.insight-scope::before {
  content: '';
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-inline-end: 5px;
  border-radius: 50%;
  vertical-align: 0.15em;
  background: var(--insight-accent);
}
.grid-chart,
.curve-chart {
  display: grid;
  grid-template-columns: 36px minmax(0, 1fr);
  align-content: center;
  gap: 5px 8px;
  margin-block: 20px;
  flex: 1;
}
.grid-latitude,
.curve-y {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  text-align: end;
}
.grid-latitude,
.grid-longitude,
.grid-legend,
.curve-y,
.curve-x,
.curve-axis-label {
  color: var(--text-secondary);
  font-size: 0.67rem;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.map-grid {
  display: grid;
  grid-template: repeat(18, minmax(0, 1fr)) / repeat(36, minmax(0, 1fr));
  aspect-ratio: 2;
  min-width: 0;
  position: relative;
  isolation: isolate;
  cursor: crosshair;
  border-bottom: 1px solid var(--line);
  border-right: 1px solid var(--line);
  background:
    linear-gradient(to right, color-mix(in srgb, var(--line) 45%, transparent) 1px, transparent 1px)
      0 0 / calc(100% / 36) 100%,
    linear-gradient(
        to bottom,
        color-mix(in srgb, var(--line) 45%, transparent) 1px,
        transparent 1px
      )
      0 0 / 100% calc(100% / 18),
    linear-gradient(to bottom, transparent calc(50% - 1px), var(--line) 50%, transparent 50%),
    var(--plot-bg);
}
.map-grid:focus-visible {
  outline: 2px solid var(--insight-accent);
  outline-offset: 3px;
}
.map-cell {
  pointer-events: none;
  margin: 1px 0 0 1px;
  background: color-mix(in srgb, var(--insight-accent) var(--cell-strength), var(--plot-bg));
}
.map-active {
  pointer-events: none;
  z-index: 1;
  outline: 1.5px solid var(--text);
  outline-offset: -1px;
}
.grid-longitude,
.grid-legend {
  grid-column: 2;
  display: flex;
  justify-content: space-between;
  gap: 7px;
}
.grid-legend {
  justify-self: end;
  align-items: center;
  margin-top: 6px;
}
.grid-gradient {
  width: clamp(36px, 14vw, 100px);
  height: 5px;
  border-radius: 2px;
  background: linear-gradient(to right, var(--plot-bg), var(--insight-accent));
}
.curve-plot {
  height: clamp(126px, 16vw, 184px);
  border-left: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  background:
    linear-gradient(to bottom, var(--line) 1px, transparent 1px) 0 0 / 100% 50%,
    var(--plot-bg);
}
.curve-plot canvas {
  display: block;
  width: 100%;
  height: 100%;
}
.curve-x {
  grid-column: 2;
  height: 1em;
  position: relative;
}
.curve-x span {
  position: absolute;
  transform: translateX(-50%);
}
.curve-x .first-tick {
  transform: none;
}
.curve-x .last-tick {
  transform: translateX(-100%);
}
.curve-axis-label {
  grid-column: 2;
  text-align: center;
}
.insight-readout {
  align-items: center;
  min-height: 48px;
  padding: 8px 10px;
  border: 1px solid color-mix(in srgb, var(--insight-accent) 24%, var(--line));
  border-radius: 7px;
  background: color-mix(in srgb, var(--insight-accent) 5%, var(--plot-bg));
}
.insight-readout > div,
.insight-readout label {
  display: grid;
}
.insight-readout strong {
  font-size: 1.02rem;
  color: var(--insight-accent);
  font-variant-numeric: tabular-nums;
}
.insight-reset {
  min-height: 40px;
  padding-inline: 7px;
  font-size: 0.74rem;
  white-space: nowrap;
  color: var(--text);
}
.insight-reset:hover {
  color: var(--insight-accent);
}
.area-readout > div {
  text-align: end;
}
.area-threshold {
  display: block;
  width: 100%;
  min-height: 34px;
  margin: 4px 0 0;
  accent-color: var(--insight-accent);
  cursor: pointer;
}
.insight-empty {
  margin-block: 25px;
  color: var(--text-secondary);
  font-size: 0.85rem;
}
@media (max-width: 500px) {
  .grid-chart,
  .curve-chart {
    grid-template-columns: 29px minmax(0, 1fr);
    column-gap: 5px;
  }
  .grid-longitude span:nth-child(even) {
    display: none;
  }
}
</style>
