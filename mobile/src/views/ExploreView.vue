<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUpRight,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Layers2,
  Link2,
  LocateFixed,
  MapPin,
  Minus,
  Plus,
  Search,
  X,
} from '@lucide/vue'
import { Capacitor } from '@capacitor/core'
import { useRoute, useRouter } from 'vue-router'
import MarsGlobe from '../components/MarsGlobe.vue'
import type { CtxState } from '../lib/ctxSurface'
import { ctxResolutionMeters } from '../lib/ctxTiles'
import {
  formatGlobeSnapshot,
  globeShareUrl,
  globeScales,
  parseGlobeSnapshot,
  type GlobeScale,
} from '../lib/globeScales'
import { atlas } from '../stores/atlas'
import { filterSlides, findSlide, nearestSlide, neighborsOf, parseSlideType } from '../lib/catalog'
import { catalogCellAt, formatCatalogCell, parseCatalogCell } from '../lib/catalogGrid'
import { formatMarsCoordinate, isMarsCoordinate } from '../lib/marsCoordinates'
import { coordinateLabel, slideTypes, typeInfo } from '../types'
import type { Slide, SlideType } from '../types'
const pageSize = 5
const formatCount = new Intl.NumberFormat('zh-CN').format
/** Records closer than this (degrees) can overlap on the globe. */
const overlapDegrees = 1.5
/** A coordinate within this distance is treated as "at" the nearest record. */
const coordinateMatchKm = 500
const catalogPanel = ref<HTMLElement>()
const route = useRoute()
const router = useRouter()
const query = ref(typeof route.query.q === 'string' ? route.query.q : '')
const type = computed(() => parseSlideType(route.query.type))
const cell = computed(() => parseCatalogCell(route.query.cell))
const filters = computed(() => ({
  type: type.value || undefined,
  cell: cell.value === null ? undefined : String(cell.value),
}))
const globe = ref<InstanceType<typeof MarsGlobe>>()
const mapStage = ref<HTMLElement>()
const focusedId = ref('')
const focusNote = ref('')
const requestedPage = ref(0)
const basemap = ref<'loading' | 'ready' | 'fallback'>('loading')
const imagery = ref<CtxState>('off')
const currentScale = ref<GlobeScale>('global')
const displayedLevel = ref<number | null>(null)
function showImageryState(state: CtxState, level: number | null): void {
  imagery.value = state
  displayedLevel.value = level
}
const sampling = computed(() => {
  if (displayedLevel.value === null) return ''
  const meters = ctxResolutionMeters(displayedLevel.value)
  return meters >= 1000
    ? `约 ${(meters / 1000).toFixed(1)} km/像素`
    : `约 ${Math.round(meters)} m/像素`
})
const imageryNotes: Record<Exclude<CtxState, 'off'>, string> = {
  loading: '正在加载 CTX 影像…',
  ready: 'CTX 轨道影像',
  partial: '部分 CTX 影像暂未载入',
  unavailable: 'CTX 影像暂未载入，显示全球底图',
  outside: '此处超出 CTX 拼接图覆盖范围',
}
const showCtx = ref(route.query.ctx !== 'off')
const showPoints = ref(route.query.points !== 'off')
const layersOpen = ref(false)
const shareNotice = ref('')
const shareFallback = ref('')
const shareField = ref<HTMLInputElement>()
let shareTimer: ReturnType<typeof setTimeout> | undefined
const coordinateOpen = ref(false)
const longitudeInput = ref('')
const latitudeInput = ref('')
const coordinateNote = ref('')
const neighbors = ref<Slide[]>([])
/** Index of the neighbor currently shown; -1 means the focused record itself. */
const neighborIndex = ref(-1)
const matches = computed(() => {
  const filtered = filterSlides(atlas.state.catalog.records, query.value, type.value)
  return cell.value === null
    ? filtered
    : filtered.filter((record) => catalogCellAt(record) === cell.value)
})
const pageCount = computed(() => Math.max(1, Math.ceil(matches.value.length / pageSize)))
const page = computed(() => Math.min(requestedPage.value, pageCount.value - 1))
const pageStart = computed(() => page.value * pageSize)
const visible = computed(() => matches.value.slice(pageStart.value, pageStart.value + pageSize))
const pageInput = ref('1')
const pageError = ref('')
const exactMatch = computed(() => findSlide(matches.value, query.value))
function syncPage() {
  pageInput.value = String(page.value + 1)
  pageError.value = ''
}
watch([page, pageCount, query, type, cell], syncPage)
function jumpToPage() {
  const value = pageInput.value.trim()
  if (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > pageCount.value) {
    pageError.value = `请输入 1 到 ${pageCount.value} 之间的整数页码`
    return
  }
  requestedPage.value = Number(value) - 1
  syncPage()
}
async function browseAroundMatch() {
  const slide = exactMatch.value
  if (!slide) return
  query.value = ''
  await nextTick()
  applyFocus(slide)
}
const basemapNote = computed(
  () =>
    ({
      loading: '正在加载全球底图…',
      ready: '底图：Solar System Scope（CC BY 4.0）',
      fallback: '底图未加载 · 点位按经纬度显示',
    })[basemap.value],
)
watch([query, type, cell], () => {
  requestedPage.value = 0
  if (focusedId.value && !matches.value.some((record) => record.id === focusedId.value))
    clearFocus()
})
function revealRecord(id: string): void {
  const index = matches.value.findIndex((record) => record.id === id)
  if (index >= 0) requestedPage.value = Math.floor(index / pageSize)
}
function applyFocus(record: Slide, note?: string, move = true): void {
  focusedId.value = record.id
  focusNote.value = note ?? `已定位 ${record.name}`
  neighbors.value = neighborsOf(matches.value, record.id, overlapDegrees)
  neighborIndex.value = -1
  if (move) globe.value?.focusPoint(record.id)
  revealRecord(record.id)
}
async function focusFromRoute() {
  const view = parseGlobeSnapshot(route.query.view)
  const key = route.query.focus
  if (!view && cell.value !== null) globe.value?.focusCell(cell.value)
  if (typeof key === 'string' && key.trim()) {
    const record = findSlide(atlas.state.catalog.records, key)
    if (
      record &&
      (!type.value || record.type === type.value) &&
      (cell.value === null || catalogCellAt(record) === cell.value)
    ) {
      if (query.value && !matches.value.some((point) => point.id === record.id)) {
        query.value = ''
        await nextTick()
        if (route.query.focus !== key) return
      }
      applyFocus(record, undefined, view === null)
    } else {
      clearFocus()
      focusNote.value = record
        ? `编号 ${key} 不在当前筛选范围`
        : atlas.state.loading
          ? `正在加载目录，稍后定位编号 ${key}`
          : `未找到编号 ${key}，请确认目录来源`
    }
  } else {
    clearFocus()
  }
  if (view) globe.value?.restoreView(view)
}
watch(
  [
    () => route.query.focus,
    () => route.query.view,
    cell,
    () => globe.value?.supportsImagery,
    () => atlas.state.catalog.version,
    () => atlas.state.loading,
  ],
  focusFromRoute,
  { flush: 'post' },
)
onMounted(() => {
  void focusFromRoute()
  if (
    !route.query.focus &&
    !route.query.view &&
    cell.value === null &&
    atlas.state.catalog.records[0]
  )
    globe.value?.focusPoint(atlas.state.catalog.records[0].id, false)
})
watch(
  () => route.query.ctx,
  (value) => {
    showCtx.value = value !== 'off'
  },
)
watch(
  () => route.query.points,
  (value) => {
    showPoints.value = value !== 'off'
  },
)
watch(
  () => route.query.q,
  (value) => {
    query.value = typeof value === 'string' ? value : ''
  },
)
function select(id: string) {
  const record = matches.value.find((item) => item.id === id)
  if (record) applyFocus(record)
}
function locateFromList(id: string) {
  select(id)
  mapStage.value?.scrollIntoView({ block: 'nearest' })
}
function cycleNeighbor() {
  const next = neighbors.value[neighborIndex.value + 1]
  if (!next) return
  neighborIndex.value += 1
  focusedId.value = next.id
  focusNote.value = `已定位 ${next.name}（相邻点位）`
  globe.value?.focusPoint(next.id)
  revealRecord(next.id)
}
function clearFocus() {
  focusedId.value = ''
  focusNote.value = ''
  neighbors.value = []
  neighborIndex.value = -1
}
function reset() {
  clearFocus()
  globe.value?.resetView()
  if (route.query.focus || route.query.view || cell.value !== null) {
    void router.replace({
      query: { ...route.query, focus: undefined, view: undefined, cell: undefined },
    })
  }
}
function turnPage(direction: number) {
  requestedPage.value = Math.max(0, Math.min(page.value + direction, pageCount.value - 1))
}
function clearFilters() {
  query.value = ''
  void router.replace({ query: { ...route.query, type: undefined, cell: undefined, q: undefined } })
}
function toggleType(next: SlideType | '') {
  const newType = next === type.value ? '' : next
  const routedRecord =
    typeof route.query.focus === 'string'
      ? findSlide(atlas.state.catalog.records, route.query.focus)
      : undefined
  const focus = !newType || routedRecord?.type === newType ? route.query.focus : undefined
  void router.replace({ query: { ...route.query, type: newType || undefined, focus } })
}
function clearCell() {
  void router.replace({ query: { ...route.query, cell: undefined } })
}
function toggleLayers() {
  layersOpen.value = !layersOpen.value
  coordinateOpen.value = false
}
function toggleCoordinates() {
  coordinateOpen.value = !coordinateOpen.value
  const view = globe.value?.getView()
  if (coordinateOpen.value && view) {
    longitudeInput.value = view.longitude.toFixed(5)
    latitudeInput.value = view.latitude.toFixed(5)
    clearCoordinateNote()
  }
  layersOpen.value = false
}
async function shareView() {
  const view = globe.value?.getView()
  if (!view) return
  const target = router.resolve({
    path: '/',
    query: {
      ...filters.value,
      q: query.value.trim() || undefined,
      view: formatGlobeSnapshot(view),
      focus: focusedId.value || undefined,
      ctx: showCtx.value ? undefined : 'off',
      points: showPoints.value ? undefined : 'off',
    },
  })
  const link = globeShareUrl(target.href, window.location.href, Capacitor.isNativePlatform())
  try {
    await navigator.clipboard.writeText(link)
    shareFallback.value = ''
    shareNotice.value = '已复制当前视图链接'
    clearTimeout(shareTimer)
    shareTimer = setTimeout(() => {
      shareNotice.value = ''
    }, 3500)
  } catch {
    shareFallback.value = link
    shareNotice.value = ''
    await nextTick()
    shareField.value?.focus()
    shareField.value?.select()
  }
}
onBeforeUnmount(() => clearTimeout(shareTimer))
function clearCoordinateNote() {
  coordinateNote.value = ''
}
function locateCoordinate() {
  const longitude = Number(longitudeInput.value)
  const latitude = Number(latitudeInput.value)
  if (
    !longitudeInput.value.trim() ||
    !latitudeInput.value.trim() ||
    !isMarsCoordinate({ longitude, latitude })
  ) {
    coordinateNote.value = '请输入有效坐标：经度 -180～180，纬度 -90～90。'
    return
  }
  coordinateNote.value = ''
  coordinateOpen.value = false
  const near = nearestSlide(matches.value, longitude, latitude)
  globe.value?.focusCoordinate(longitude, latitude)
  if (!near || near.distanceKm > coordinateMatchKm) {
    focusedId.value = ''
    neighbors.value = []
    neighborIndex.value = -1
    focusNote.value = `已定位坐标 ${formatMarsCoordinate({ longitude, latitude })}`
    coordinateNote.value = near
      ? `坐标 ${coordinateMatchKm} km 内没有匹配记录（最近约 ${Math.round(near.distanceKm)} km）。`
      : '当前筛选没有可比较的记录。'
    return
  }
  applyFocus(
    near.slide,
    `坐标 ${formatMarsCoordinate({ longitude, latitude })} 最近记录 ${
      near.slide.sourceId ?? near.slide.id
    } · 约 ${Math.round(near.distanceKm)} km`,
    false,
  )
}
</script>
<template>
  <section class="explore-view">
    <div class="explore-heading">
      <div>
        <h1>探索火星</h1>
      </div>
      <div class="explore-actions">
        <RouterLink class="secondary-button" :to="{ path: '/statistics', query: filters }"
          >目录统计</RouterLink
        >
      </div>
    </div>
    <div ref="mapStage" class="globe-stage" :class="{ 'has-ctx': imagery !== 'off' }">
      <div class="globe-topline">
        <div
          v-if="globe?.supportsImagery"
          class="scale-switch"
          role="group"
          aria-label="球面影像尺度"
        >
          <button
            v-for="scale in globeScales"
            :key="scale.id"
            type="button"
            :aria-pressed="currentScale === scale.id"
            @pointerdown="globe?.warmScale(scale.id)"
            @click="globe?.selectScale(scale.id)"
          >
            {{ scale.label }}
          </button>
        </div>
        <span v-if="type">{{ typeInfo[type].name }}</span>
        <span v-else-if="atlas.state.catalog.mode === 'demo'">演示数据</span>
      </div>
      <MarsGlobe
        ref="globe"
        :points="matches"
        :selected-id="focusedId"
        :show-ctx="showCtx"
        :show-points="showPoints"
        @select="select"
        @basemap="basemap = $event"
        @imagery="showImageryState"
        @scale="currentScale = $event"
      />
      <div class="globe-tools" role="group" aria-label="火星球工具">
        <button class="icon-button" aria-label="放大火星球" @click="globe?.zoomIn()">
          <Plus :size="20" /></button
        ><button class="icon-button" aria-label="缩小火星球" @click="globe?.zoomOut()">
          <Minus :size="20" /></button
        ><button
          v-if="globe?.supportsImagery"
          class="icon-button"
          aria-label="地图图层"
          title="地图图层"
          :aria-expanded="layersOpen"
          @click="toggleLayers"
        >
          <Layers2 :size="18" /></button
        ><button
          v-if="globe?.supportsImagery"
          class="icon-button"
          aria-label="复制当前视图"
          title="复制当前视图"
          @click="shareView"
        >
          <Link2 :size="18" /></button
        ><button
          class="icon-button"
          aria-label="按坐标定位"
          :aria-pressed="coordinateOpen"
          @click="toggleCoordinates"
        >
          <MapPin :size="19" /></button
        ><button class="icon-button" aria-label="复位火星球" @click="reset">
          <LocateFixed :size="19" />
        </button>
      </div>
      <fieldset v-if="layersOpen" class="layer-panel">
        <legend>地图图层</legend>
        <label><input v-model="showCtx" type="checkbox" /> CTX 近景影像</label>
        <label><input v-model="showPoints" type="checkbox" /> 滑坡点位</label>
      </fieldset>
      <div v-if="shareFallback" class="share-view-fallback">
        <label for="share-map-link">当前视图链接</label>
        <input id="share-map-link" ref="shareField" :value="shareFallback" readonly />
        <button type="button" class="text-button" @click="shareFallback = ''">关闭</button>
      </div>
      <p v-else-if="shareNotice" class="share-view-notice" role="status">{{ shareNotice }}</p>
      <form v-if="coordinateOpen" class="coordinate-panel" @submit.prevent="locateCoordinate">
        <label>
          经度
          <input
            v-model="longitudeInput"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            placeholder="-180～180"
            @input="clearCoordinateNote"
          />
        </label>
        <label>
          纬度
          <input
            v-model="latitudeInput"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            placeholder="-90～90"
            @input="clearCoordinateNote"
          />
        </label>
        <button type="submit" class="secondary-button">定位</button>
        <p v-if="coordinateNote" class="coordinate-note" role="status">{{ coordinateNote }}</p>
      </form>
      <div
        class="globe-footer"
        :class="{ 'shows-ctx': imagery !== 'off' }"
        :data-imagery="imagery"
        :data-imagery-level="displayedLevel"
      >
        <template v-if="imagery === 'off'">
          <span>{{ basemapNote }}</span>
        </template>
        <template v-else>
          <span role="status">{{ imageryNotes[imagery] }}</span>
          <span v-if="sampling" class="ctx-sampling" title="当前已显示瓦片的南北向采样间距">{{
            sampling
          }}</span>
          <button
            v-if="imagery === 'partial' || imagery === 'unavailable'"
            type="button"
            class="ctx-action"
            @click="globe?.retryImagery()"
          >
            重试
          </button>
          <a
            class="ctx-credit"
            href="https://murray-lab.caltech.edu/CTX/"
            target="_blank"
            rel="noopener noreferrer"
            >NASA/JPL/MSSS · Caltech Murray Lab · Esri</a
          >
        </template>
      </div>
      <button
        class="catalog-jump"
        aria-label="向下查看滑坡目录"
        @click="catalogPanel?.scrollIntoView({ block: 'start' })"
      >
        <ChevronDown :size="23" />
      </button>
    </div>
    <section ref="catalogPanel" class="catalog-panel" aria-labelledby="explore-catalog-title">
      <div class="catalog-toolbar">
        <div class="catalog-heading">
          <h2 id="explore-catalog-title">滑坡目录</h2>
          <RouterLink
            class="catalog-atlas-link mobile-stats"
            :to="{ path: '/statistics', query: filters }"
            >目录统计</RouterLink
          >
          <RouterLink class="catalog-atlas-link" to="/atlas">
            典型案例 <ArrowUpRight :size="15" aria-hidden="true" />
          </RouterLink>
        </div>
        <div class="search-box catalog-search">
          <Search :size="17" aria-hidden="true" />
          <input
            v-model="query"
            aria-label="搜索滑坡编号、名称或说明"
            placeholder="搜索滑坡编号或名称"
            inputmode="search"
            @keydown.enter.prevent="!$event.isComposing && browseAroundMatch()"
            @keydown.esc="query = ''"
          />
          <button
            v-if="query"
            type="button"
            class="icon-button"
            aria-label="清除搜索"
            @click="query = ''"
          >
            <X :size="15" />
          </button>
        </div>
        <button v-if="exactMatch" type="button" class="browse-around" @click="browseAroundMatch">
          查看{{ exactMatch.name }}所在页及相邻编号 <ChevronRight :size="16" />
        </button>
        <div class="catalog-filters" role="group" aria-label="类型筛选">
          <button type="button" :aria-pressed="!type" @click="toggleType('')">全部</button>
          <button
            v-for="t in slideTypes"
            :key="t"
            type="button"
            :aria-pressed="type === t"
            :style="{ '--filter-color': typeInfo[t].color }"
            @click="toggleType(t)"
          >
            <span class="filter-dot" aria-hidden="true"></span>
            {{ typeInfo[t].name }}
          </button>
        </div>
        <div v-if="cell !== null" class="catalog-region">
          <span>{{ formatCatalogCell(cell) }}</span>
          <button type="button" class="text-button" @click="clearCell">清除范围</button>
        </div>
      </div>
      <div v-if="focusNote" class="catalog-focus">
        <p role="status"><LocateFixed :size="14" aria-hidden="true" /> {{ focusNote }}</p>
        <button
          v-if="neighbors.length > neighborIndex + 1"
          type="button"
          class="catalog-neighbor"
          @click="cycleNeighbor"
        >
          下一相邻点位（{{ neighborIndex + 2 }}/{{ neighbors.length }}）
          <ChevronRight :size="13" />
        </button>
        <span v-else-if="neighbors.length">已到最后一个相邻点位</span>
      </div>
      <p v-if="atlas.state.loading" class="catalog-loading" role="status">正在更新目录…</p>
      <ul v-if="visible.length" id="explore-catalog-list" class="catalog-list">
        <li
          v-for="slide in visible"
          :key="slide.id"
          class="catalog-row"
          :class="{ 'is-located': slide.id === focusedId }"
          :style="{ '--entry-color': typeInfo[slide.type].color }"
          :data-slide-id="slide.id"
        >
          <RouterLink
            class="catalog-record-link"
            :to="{ name: 'catalog-record', params: { id: slide.id }, query: filters }"
            :aria-label="`查看${slide.name}详情`"
          >
            <span class="catalog-place">
              <span class="catalog-record-title">
                <strong>{{ slide.name }}</strong>
                <ChevronRight :size="13" aria-hidden="true" />
              </span>
              <span class="catalog-coordinates">
                {{ coordinateLabel(slide.longitude, slide.latitude) }}
              </span>
            </span>
            <span class="catalog-kind">
              <span>{{ typeInfo[slide.type].name }}</span>
              <span v-if="slide.areaKm2 !== null">{{ slide.areaKm2.toFixed(2) }} km²</span>
            </span>
          </RouterLink>
          <button
            class="icon-button catalog-locate"
            type="button"
            :aria-label="`定位${slide.name}`"
            :aria-pressed="slide.id === focusedId"
            title="在火星球上定位"
            @click="locateFromList(slide.id)"
          >
            <Crosshair :size="18" aria-hidden="true" />
          </button>
        </li>
      </ul>
      <div v-else-if="!atlas.state.loading" class="catalog-empty">
        <p role="status">没有匹配的滑坡</p>
        <button type="button" @click="clearFilters">清除筛选</button>
      </div>
      <div v-if="visible.length" class="catalog-pagination">
        <span role="status">
          {{ formatCount(pageStart + 1)
          }}<template v-if="visible.length > 1"
            >–{{ formatCount(pageStart + visible.length) }}</template
          >
          / {{ formatCount(matches.length) }} 条
        </span>
        <div v-if="pageCount > 1" class="page-controls">
          <button
            class="icon-button"
            type="button"
            aria-label="上一页"
            aria-controls="explore-catalog-list"
            :disabled="page === 0"
            @click="turnPage(-1)"
          >
            <ChevronLeft :size="18" />
          </button>
          <form class="page-jump" @submit.prevent="jumpToPage">
            <input
              v-model="pageInput"
              aria-label="跳转页码"
              :aria-invalid="!!pageError"
              inputmode="numeric"
              enterkeyhint="go"
              autocomplete="off"
              @focus="($event.target as HTMLInputElement).select()"
              @input="pageError = ''"
              @keydown.esc="syncPage"
            />
            <span>/ {{ pageCount }} 页</span>
            <button type="submit" aria-controls="explore-catalog-list">跳转</button>
          </form>
          <button
            class="icon-button"
            type="button"
            aria-label="下一页"
            aria-controls="explore-catalog-list"
            :disabled="page + 1 === pageCount"
            @click="turnPage(1)"
          >
            <ChevronRight :size="18" />
          </button>
        </div>
        <p v-if="pageError" role="alert" class="page-error">{{ pageError }}</p>
      </div>
    </section>
  </section>
</template>

<style scoped>
.layer-panel,
.share-view-fallback,
.share-view-notice {
  position: absolute;
  z-index: 2;
  margin: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--text);
  font-size: var(--text-sm);
}
.layer-panel {
  top: 50%;
  right: 52px;
  transform: translateY(-50%);
  display: grid;
  gap: var(--space-sm);
  width: max-content;
  max-width: calc(100% - 64px);
  padding: var(--space-sm) var(--space-md);
}
.layer-panel legend {
  padding-inline: 4px;
  background: var(--surface);
}
.layer-panel label {
  display: flex;
  align-items: center;
  min-height: 30px;
  gap: 8px;
}
.layer-panel input {
  accent-color: var(--accent);
}
.share-view-fallback,
.share-view-notice {
  top: 58px;
  left: 0;
  max-width: calc(100% - 56px);
  padding: var(--space-sm);
}
.share-view-fallback {
  width: 280px;
  display: grid;
  gap: var(--space-xs);
}
.share-view-fallback input {
  min-width: 0;
}
.catalog-region {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-xs);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}
.filter-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-inline-end: 3px;
  border-radius: 50%;
  background: var(--filter-color);
  vertical-align: 0.12em;
}
.scale-switch {
  display: inline-flex;
  align-self: start;
  padding: 3px;
  gap: 2px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--surface);
  pointer-events: auto;
}
.scale-switch button {
  min-height: 36px;
  padding: 0 11px;
  background: transparent;
  color: var(--text-secondary);
  border: 0;
  border-radius: 5px;
  font: inherit;
  cursor: pointer;
}
.scale-switch button[aria-pressed='true'] {
  background: var(--accent);
  color: var(--color-accent-ink);
  font-weight: 650;
}
.scale-switch button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.ctx-sampling {
  font-variant-numeric: tabular-nums;
}
@media (pointer: coarse) {
  .scale-switch button {
    min-height: 44px;
    min-width: 44px;
  }
}
.has-ctx .globe-topline span,
.has-ctx :deep(.globe-coordinate) {
  background: rgb(15 13 11 / 84%);
  color: #f8f3eb;
  border-radius: var(--radius-control);
  padding: 3px 7px;
}
.globe-footer {
  align-items: center;
  flex-wrap: wrap;
  row-gap: 2px;
}
.globe-footer.shows-ctx {
  width: fit-content;
  max-width: calc(100% - 85px);
  padding: 4px 8px;
  background: rgb(15 13 11 / 88%);
  color: #f8f3eb;
  border-radius: var(--radius-control);
}
.ctx-action,
.ctx-credit {
  pointer-events: auto;
}
.ctx-action {
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--accent);
  font: inherit;
  cursor: pointer;
}
.ctx-credit {
  color: inherit;
  font-size: 11px;
  text-decoration: underline;
  text-underline-offset: 2px;
}
@media (max-width: 899px) {
  .globe-stage {
    display: flex;
    flex-direction: column;
    height: auto;
    min-width: 0;
    overflow: visible;
  }
  .globe-topline,
  .globe-tools,
  .globe-footer,
  .layer-panel,
  .share-view-fallback,
  .share-view-notice,
  .coordinate-panel {
    position: static;
    transform: none;
  }
  .globe-topline {
    align-items: center;
    gap: 8px;
  }
  .globe-topline > span {
    flex: none;
    background: none;
    color: var(--text-secondary);
    padding: 0;
  }
  .scale-switch {
    flex: 1;
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    padding: 0;
    border: 0;
    border-bottom: 1px solid var(--line);
    border-radius: 0;
    background: none;
  }
  .scale-switch button {
    min-height: 44px;
    padding: 0;
    font-size: 14px;
    position: relative;
  }
  .scale-switch button[aria-pressed='true'] {
    background: none;
    color: var(--accent);
  }
  .scale-switch button[aria-pressed='true']::after {
    content: '';
    position: absolute;
    inset: auto 25% -1px;
    height: 3px;
    border-radius: 3px;
    background: currentColor;
  }
  .globe-stage > .mars-globe {
    height: auto;
    min-height: 0;
    aspect-ratio: 1;
    max-height: clamp(235px, 46svh, 460px);
    overflow: visible;
  }
  /* Keep the scale at its computed pixel width, in the row below the canvas. */
  .globe-stage :deep(.globe-scale-bar) {
    inset: 100% 0 auto auto;
    padding: 0;
    background: none;
    color: var(--text-secondary);
  }
  .globe-stage :deep(.globe-coordinate) {
    font-size: clamp(10px, 3vw, 12px);
    line-height: 20px;
    white-space: nowrap;
    inset: 100% auto auto 0;
    padding: 0;
    background: none;
    color: var(--text);
  }
  .globe-footer,
  .globe-footer.shows-ctx {
    order: 1;
    width: 100%;
    min-height: 24px;
    max-width: none;
    padding: 0 98px 0 0;
    gap: 3px 9px;
    align-content: flex-start;
    align-items: center;
    background: none;
    color: var(--muted);
    font-size: 11px;
    line-height: 1.5;
  }
  .globe-stage:has(.pin-return) .globe-footer {
    margin-top: 61px;
    padding-right: 0;
  }
  .globe-stage:has(.globe-coordinate):not(:has(.pin-return)) .globe-footer {
    margin-top: 23px;
    padding-right: 0;
    min-height: 18px;
  }
  .globe-tools {
    order: 2;
    flex-direction: row;
    justify-content: space-evenly;
    align-self: center;
    width: min(100%, 460px);
    margin-top: 8px;
    padding: 2px 0;
    border-radius: 14px;
  }
  .globe-tools .icon-button {
    width: 44px;
    height: 44px;
    border-radius: 10px;
    border: none;
  }
  .globe-tools .icon-button[aria-expanded='true'] {
    color: var(--accent);
    background: var(--surface-raised, #30251d);
  }
  .layer-panel,
  .share-view-fallback,
  .share-view-notice,
  .coordinate-panel {
    order: 3;
    width: 100%;
    max-width: 100%;
    min-width: 0;
    margin-top: 8px;
  }
  .layer-panel {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-around;
  }
}
.explore-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.explore-actions a {
  white-space: nowrap;
}
.catalog-panel {
  min-width: 0;
  align-self: start;
  margin-block: var(--space-lg) 0;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}
.catalog-toolbar {
  display: grid;
  gap: var(--space-xs);
  padding: var(--space-xs) var(--space-md) var(--space-sm);
}
.catalog-heading,
.catalog-atlas-link,
.catalog-pagination {
  display: flex;
  align-items: center;
}
.catalog-heading {
  justify-content: space-between;
  gap: var(--space-xs);
}
.catalog-heading h2 {
  font-size: 1.125rem;
  font-weight: 600;
}
.catalog-atlas-link {
  gap: var(--space-2xs);
  min-height: 44px;
  color: var(--accent-hover);
  font-size: var(--text-sm);
  white-space: nowrap;
}
.catalog-atlas-link:hover {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}
.catalog-search {
  height: 44px;
  padding-inline: var(--space-sm) 0;
  border-color: var(--line);
  border-radius: 9px;
  background: var(--bg);
}
.catalog-search input {
  font-size: 1rem;
  padding-inline-end: var(--space-xs);
}
.catalog-search .icon-button {
  flex: 0 0 44px;
}
.catalog-filters {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--space-2xs);
}
.catalog-filters button {
  --filter-color: var(--accent-hover);
  min-height: 44px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 8px;
  color: var(--muted);
  font-size: 0.8rem;
}
.catalog-filters button:hover {
  background: var(--surface-raised);
  color: var(--text);
}
.catalog-filters button[aria-pressed='true'] {
  border-color: color-mix(in oklab, var(--filter-color) 35%, var(--surface));
  background: color-mix(in oklab, var(--filter-color) 12%, var(--surface));
  color: var(--filter-color);
  font-weight: 600;
}
.catalog-list {
  list-style: none;
  margin: 0;
  padding: 0 var(--space-xs);
  border-block: 1px solid var(--line);
  background: color-mix(in oklab, var(--bg) 45%, var(--surface));
}
.catalog-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 44px;
  align-items: center;
  gap: var(--space-2xs);
  padding-inline-end: var(--space-2xs);
}
.catalog-row + .catalog-row {
  border-top: 1px solid var(--line);
}
.catalog-row.is-located {
  background: var(--selected-bg);
  box-shadow: inset 2px 0 var(--accent);
}
.catalog-record-link {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-xs);
  min-height: 57px;
  padding: var(--space-2xs) var(--space-xs);
  border-radius: var(--radius-control);
}
.catalog-record-link:hover {
  background: var(--surface-raised);
}
.catalog-place,
.catalog-kind {
  display: grid;
  gap: 2px;
  min-width: 0;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.catalog-record-title {
  display: flex;
  align-items: center;
  gap: var(--space-2xs);
}
.catalog-record-title strong {
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: var(--text-sm);
  font-weight: 600;
}
.catalog-record-title svg,
.catalog-coordinates,
.catalog-kind > span + span {
  color: var(--muted);
  font-size: var(--text-xs);
}
.catalog-kind {
  justify-items: end;
  margin-inline-end: var(--space-2xs);
  color: var(--entry-color);
  font-size: 0.8rem;
}
.catalog-locate {
  color: var(--text-secondary);
  border-radius: 8px;
}
.catalog-locate:hover,
.catalog-locate[aria-pressed='true'] {
  color: var(--accent-hover);
  background: var(--surface-raised);
}
.catalog-focus,
.catalog-loading,
.catalog-empty {
  padding-inline: var(--space-md);
  font-size: var(--text-sm);
}
.catalog-focus {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--space-xs);
  padding-block: var(--space-2xs);
  border-top: 1px solid var(--line);
  color: var(--accent-hover);
}
.catalog-focus p,
.catalog-neighbor {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2xs);
}
.catalog-neighbor {
  min-height: 44px;
  margin-inline-start: auto;
  padding: 0;
}
.catalog-neighbor:hover,
.catalog-empty button:hover {
  text-decoration: underline;
}
.catalog-focus > span,
.catalog-loading,
.catalog-empty p {
  color: var(--muted);
}
.catalog-loading {
  padding-block: var(--space-xs);
}
.catalog-empty {
  padding-block: var(--space-md);
  border-top: 1px solid var(--line);
  text-align: center;
}
.catalog-empty button {
  min-height: 44px;
  color: var(--accent-hover);
}
.page-controls {
  display: flex;
  align-items: center;
}
.browse-around,
.page-jump {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  white-space: nowrap;
}
.browse-around,
.page-jump button {
  justify-content: center;
  min-height: 44px;
  color: var(--accent-hover);
  padding: 0 6px;
}
.page-jump input {
  width: 54px;
  height: 38px;
  border-radius: 8px;
  border: 1px solid var(--line);
  background: var(--bg);
  color: var(--text);
  font-size: 16px;
  text-align: center;
}
.page-jump input:focus-visible {
  outline: 2px solid var(--accent);
}
.page-jump span {
  color: var(--muted);
}
.page-error {
  width: 100%;
  color: var(--accent-hover);
  font-size: 13px;
  text-align: center;
}
.catalog-pagination {
  flex-wrap: wrap;
  justify-content: center;
  gap: 2px;
  min-height: 56px;
  padding: 6px;
}
.catalog-pagination > span {
  flex: 1 0 max-content;
  white-space: nowrap;
  text-align: center;
  color: var(--muted);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
}
.catalog-pagination .icon-button {
  flex: 0 0 44px;
  border-radius: 8px;
  color: var(--text-secondary);
}
@media (min-width: 900px) {
  .catalog-panel {
    margin-block-start: 0;
  }
}
.catalog-jump,
.catalog-atlas-link.mobile-stats {
  display: none;
}
@media (max-width: 600px) {
  .explore-view {
    padding-top: 0;
  }
  .explore-heading {
    display: none;
  }
  .catalog-atlas-link.mobile-stats {
    display: flex;
    margin-left: auto;
  }
  .globe-stage {
    /* Reserve the app header and fixed navigation, including the gesture inset. */
    min-height: calc(100dvh - 64px - 72px - var(--safe-bottom));
  }
  .globe-stage > .mars-globe {
    margin-block: auto;
    width: 100%;
    height: clamp(190px, calc(100dvh - 349px - var(--safe-bottom)), 102vw);
    max-height: none;
  }
  .globe-stage:has(.pin-return) > .mars-globe {
    height: clamp(180px, calc(100dvh - 387px - var(--safe-bottom)), 102vw);
  }
  .catalog-jump {
    display: grid;
    place-items: center;
    order: 4;
    width: 100%;
    min-height: 44px;
    color: var(--muted);
  }
}
@media (max-width: 360px) {
  .catalog-filters .filter-dot {
    display: none;
  }
}
</style>
