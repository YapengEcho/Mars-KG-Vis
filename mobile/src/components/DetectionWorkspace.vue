<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ImagePlus, ScanLine, X } from '@lucide/vue'
import DetectionExampleCard from './DetectionExample.vue'
import { fetchDetectionExample, type DetectionExample } from '../lib/detectionExample'
import { publicAssetUrl } from '../lib/publicAssets'
import { fetchCapabilities } from '../services/api'
import { submitDetection } from '../services/recognition'
const route = useRoute()
const router = useRouter()
const service = ref<'checking' | 'ready' | 'closed' | 'offline'>('checking')
const file = ref<File | null>(null)
const preview = ref('')
const dimensions = ref<{ width: number; height: number } | null>(null)
const imageValid = ref(true)
const message = ref('')
const busy = ref(false)
const choosingSample = ref(false)
const example = ref<DetectionExample | null>(null)
const MAX_SIDE = 2048
const MAX_PIXELS = 2048 * 2048
let active = true
let sampleRequest: AbortController | undefined
const exampleRequest = new AbortController()
let connection = 0
function offline() {
  connection++
  service.value = 'offline'
}
async function connect() {
  if (!navigator.onLine) return offline()
  const attempt = ++connection
  service.value = 'checking'
  try {
    const cap = await fetchCapabilities()
    if (!active || attempt !== connection) return
    service.value = cap?.detection.available ? 'ready' : cap ? 'closed' : 'offline'
  } catch {
    if (active && attempt === connection) service.value = 'offline'
  }
}
onMounted(() => {
  window.addEventListener('online', connect)
  window.addEventListener('offline', offline)
  void connect()
  void fetchDetectionExample(AbortSignal.any([exampleRequest.signal, AbortSignal.timeout(8000)]))
    .then((sample) => {
      if (active) example.value = sample
    })
    .catch(() => {})
})
function clear() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  file.value = null
  dimensions.value = null
  imageValid.value = true
  message.value = ''
}
function choose(selected: File) {
  if (!['image/png', 'image/jpeg'].includes(selected.type)) {
    message.value = '请选择 PNG 或 JPEG 图片。'
    return
  }
  if (!selected.size) {
    message.value = '图片为空，请重新选择。'
    return
  }
  if (selected.size > 8 * 1024 * 1024) {
    message.value = '请选择不超过 8 MB 的图片。'
    return
  }
  file.value = selected
  imageValid.value = false
  preview.value = URL.createObjectURL(selected)
  dimensions.value = null
  const image = new Image()
  image.onload = () => {
    if (file.value !== selected) return
    const width = image.naturalWidth
    const height = image.naturalHeight
    imageValid.value = width > 0 && height > 0
    dimensions.value = { width, height }
    if (width * height > MAX_PIXELS || Math.max(width, height) > MAX_SIDE) {
      imageValid.value = false
      message.value = `图片为 ${width}×${height}，超过检测限制：最长边不超过 2048 像素，总像素不超过 2048×2048。`
    }
  }
  image.onerror = () => {
    if (file.value !== selected) return
    imageValid.value = false
    message.value = '无法读取该图片，请重新选择有效的 CTX 裁图。'
  }
  image.src = preview.value
}
function pick(event: Event) {
  const input = event.target as HTMLInputElement
  const selected = input.files?.[0]
  input.value = ''
  if (!selected) return
  clear()
  choose(selected)
}
async function loadSample() {
  const sample = example.value
  if (!sample || busy.value || choosingSample.value) return
  clear()
  choosingSample.value = true
  const controller = new AbortController()
  sampleRequest = controller
  try {
    const response = await fetch(publicAssetUrl(sample.imagePath), {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
    })
    if (!response.ok) throw new Error('CTX example unavailable')
    const blob = await response.blob()
    if (blob.type !== 'image/png') throw new Error('Invalid CTX example')
    if (active) choose(new File([blob], `CTX-${sample.sourceId}.png`, { type: blob.type }))
  } catch {
    if (active) message.value = '示例影像暂时无法加载，可以重试或选择本机裁图。'
  } finally {
    if (active) choosingSample.value = false
    sampleRequest = undefined
  }
}
async function submit() {
  if (!file.value || !imageValid.value || service.value !== 'ready' || busy.value) return
  busy.value = true
  message.value = ''
  try {
    const task = await submitDetection(file.value)
    if (active && route.query.mode === 'detect') {
      clear()
      await router.replace({ path: '/recognize', query: { mode: 'detect', task: task.taskId } })
    }
  } catch (e) {
    if (active)
      message.value = `${e instanceof Error ? e.message : '提交失败。'} 若网络中断，请先到“我的”查看是否已有记录，避免重复提交。`
  } finally {
    if (active) busy.value = false
  }
}
onBeforeUnmount(() => {
  window.removeEventListener('online', connect)
  window.removeEventListener('offline', offline)
  active = false
  exampleRequest.abort()
  sampleRequest?.abort()
  clear()
})
</script>
<template>
  <p v-if="service === 'checking'" role="status" class="service-status">正在检查检测服务…</p>
  <div v-else class="recognition-workspace detection-workspace">
    <div v-if="service === 'ready'" class="upload-column">
      <div class="service-status" role="status">检测服务已连接</div>
      <label class="upload-area" :class="{ 'has-image': preview }">
        <img v-if="preview" :src="preview" alt="待检测图片预览" /><template v-else
          ><ImagePlus :size="34" :stroke-width="1.4" /><strong>选择 CTX 裁图</strong
          ><span>PNG / JPEG，最大 8 MB；最长边不超过 2048，总像素不超过 2048×2048</span></template
        >
        <input
          type="file"
          accept="image/png,image/jpeg"
          aria-label="选择待检测 CTX 裁图"
          :disabled="busy || choosingSample"
          @change="pick"
        />
      </label>
      <div v-if="file" class="file-row">
        <span class="file-meta"
          >{{ file.name
          }}<em v-if="dimensions">{{ dimensions.width }}×{{ dimensions.height }}</em></span
        ><button class="icon-button" aria-label="移除图片" :disabled="busy" @click="clear">
          <X :size="18" />
        </button>
      </div>
      <button
        class="primary-button full-width"
        :disabled="!file || !imageValid || busy || choosingSample"
        @click="submit"
      >
        <ScanLine :size="18" />{{ busy ? '正在提交…' : '开始检测' }}
      </button>
      <p v-if="message" role="alert" class="notice">{{ message }}</p>
    </div>
    <DetectionExampleCard v-if="example" :example="example">
      <button
        v-if="service === 'ready'"
        class="secondary-button"
        type="button"
        :disabled="busy || choosingSample"
        @click="loadSample"
      >
        {{ choosingSample ? '正在加载影像…' : '使用这张图检测' }}
      </button>
    </DetectionExampleCard>
    <div v-else-if="service === 'ready'" class="sample-column">
      <div class="section-heading"><h2>检测流程</h2></div>
      <ol class="detect-steps">
        <li>上传包含周围地貌的 CTX 裁图。</li>
        <li>点选候选框，放大检查位置和分类结果。</li>
      </ol>
      <p class="muted">未检出表示当前阈值下没有保留候选框。检测结果需人工复核。</p>
    </div>
    <div v-if="service !== 'ready'" class="detection-unavailable" role="status">
      <h2>{{ service === 'closed' ? '本站暂未开放实时检测' : '暂时无法连接检测服务' }}</h2>
      <p>有裁好的单目标 CTX 影像，可以先用单图分类。</p>
      <div class="detection-actions">
        <RouterLink to="/recognize" class="primary-button">试试单图分类</RouterLink>
        <button
          v-if="service === 'offline'"
          type="button"
          class="secondary-button"
          @click="connect"
        >
          重试连接
        </button>
      </div>
    </div>
  </div>
</template>
<style scoped>
@media (min-width: 900px) {
  .recognition-workspace.detection-workspace {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.detection-unavailable {
  display: grid;
  justify-items: start;
  align-self: start;
  gap: var(--space-sm);
  padding: clamp(20px, 5vw, 32px);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-control);
}
.detection-unavailable:only-child {
  grid-column: 1 / -1;
}
.detection-unavailable h2,
.detection-unavailable p {
  margin: 0;
}
.detection-unavailable p {
  color: var(--text-secondary);
}
.detection-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  margin-top: var(--space-xs);
}
.detect-steps {
  margin: 0;
  padding-inline-start: 1.25em;
  color: var(--text-secondary);
  line-height: 1.8;
}
</style>
