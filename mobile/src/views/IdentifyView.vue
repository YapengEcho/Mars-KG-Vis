<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ImagePlus, ScanLine, X } from '@lucide/vue'
import RecognitionResult from '../components/RecognitionResult.vue'
import DetectionWorkspace from '../components/DetectionWorkspace.vue'
import DetectionResult from '../components/DetectionResult.vue'
import { fetchCapabilities } from '../services/api'
import { submitRecognition } from '../services/recognition'
import { publicAssetUrl } from '../lib/publicAssets'
import { sampleById, trialSamples } from '../lib/samples'
const router = useRouter()
const route = useRoute()
const available = ref(false)
const serviceText = ref('正在检查识别服务…')
const file = ref<File | null>(null)
const preview = ref('')
const dimensions = ref<{ width: number; height: number } | null>(null)
const imageValid = ref(true)
const message = ref('')
const busy = ref(false)
const choosing = ref(false)
const selectedSampleId = ref('')
const MAX_IMAGE_PIXELS = 4096 * 4096
const MAX_IMAGE_SIDE = 8192
let selection = 0
let active = true
const taskId = computed(() => (typeof route.query.task === 'string' ? route.query.task : ''))
const mode = computed(() => (route.query.mode === 'detect' ? 'detect' : 'classify'))
const resultSampleId = computed(() => {
  const { recognitionSampleId, recognitionSampleTaskId } = router.options.history.state
  if (taskId.value === recognitionSampleTaskId && typeof recognitionSampleId === 'string')
    return recognitionSampleId
})
let connection = 0
function offline() {
  connection++
  available.value = false
  serviceText.value = '网络已断开，恢复连接后将重新检查服务'
}
async function connect() {
  if (!navigator.onLine) return offline()
  const attempt = ++connection
  serviceText.value = '正在检查识别服务…'
  available.value = false
  try {
    const cap = await fetchCapabilities()
    if (!active || attempt !== connection) return
    available.value = Boolean(cap?.classifier.available && cap.classifier.screeningAvailable)
    if (available.value) serviceText.value = '单图识别服务已连接'
    else if (cap?.classifier.available) serviceText.value = '滑坡初筛服务尚未就绪'
    else serviceText.value = '识别服务未连接'
  } catch {
    if (active && attempt === connection) serviceText.value = '暂时无法连接识别服务'
  }
}
onMounted(() => {
  window.addEventListener('online', connect)
  window.addEventListener('offline', offline)
  void connect()
})
function clear() {
  selection++
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  file.value = null
  dimensions.value = null
  imageValid.value = true
  message.value = ''
  selectedSampleId.value = ''
  choosing.value = false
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
    if (width * height > MAX_IMAGE_PIXELS || Math.max(width, height) > MAX_IMAGE_SIDE) {
      imageValid.value = false
      message.value = `图片为 ${width}×${height}，超过单图限制：总像素不超过 4096×4096，最长边不超过 8192 像素。`
    }
  }
  image.onerror = () => {
    if (file.value !== selected) return
    imageValid.value = false
    message.value = '无法读取该图片，请重新选择有效的裁图。'
  }
  image.src = preview.value
}
async function pick(event: Event) {
  const input = event.target as HTMLInputElement
  const selected = input.files?.[0]
  input.value = ''
  if (!selected) return
  clear()
  choose(selected)
  await router.replace('/recognize')
}
async function useSample(id: string) {
  if (busy.value) return
  clear()
  const sample = sampleById(id)
  if (!sample) {
    message.value = '未找到这张影像。'
    return
  }
  const revision = selection
  choosing.value = true
  try {
    const response = await fetch(publicAssetUrl(sample.imageUrl), {
      signal: AbortSignal.timeout(10000),
    })
    if (!response.ok) throw new Error('影像加载失败。')
    const blob = await response.blob()
    if (!active || selection !== revision) return
    choose(new File([blob], `${id}.png`, { type: 'image/png' }))
    selectedSampleId.value = sample.id
  } catch (e) {
    if (active && revision === selection)
      message.value =
        e instanceof Error && e.name === 'TimeoutError'
          ? '样例加载超时，请检查网络后重试。'
          : '样例加载失败，请检查网络后重试。'
  } finally {
    if (active && revision === selection) choosing.value = false
  }
}
watch(
  () => route.query.sample,
  (value) => {
    if (typeof value === 'string') void useSample(value)
  },
  { immediate: true },
)
async function submit() {
  if (!file.value || !imageValid.value || !available.value || busy.value) return
  busy.value = true
  message.value = ''
  const sample = sampleById(selectedSampleId.value)
  try {
    const task = await submitRecognition(file.value, sample?.roi)
    if (active && mode.value === 'classify') {
      clear()
      await router.replace({
        path: '/recognize',
        query: { task: task.taskId },
        state: {
          recognitionSampleId: sample?.id ?? null,
          recognitionSampleTaskId: sample ? task.taskId : null,
        },
      })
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
  clear()
})
</script>
<template>
  <section class="content-view identify-view">
    <div class="page-heading">
      <h1>滑坡识别</h1>
      <p v-if="mode === 'detect'">在 CTX 影像中定位疑似滑坡，并判断候选类型。</p>
      <p v-else>上传裁好的 CTX 影像。先筛查是否含滑坡，再判断类型。</p>
    </div>
    <nav class="mode-tabs" aria-label="识别方式">
      <RouterLink to="/recognize" :class="{ active: mode === 'classify' }">单图分类</RouterLink>
      <RouterLink
        :to="{ path: '/recognize', query: { mode: 'detect' } }"
        :class="{ active: mode === 'detect' }"
        >CTX 裁图检测</RouterLink
      >
    </nav>
    <template v-if="mode === 'detect'">
      <DetectionResult v-if="taskId" :key="taskId" :task-id="taskId" />
      <DetectionWorkspace v-else />
      <div v-if="taskId" class="sample-actions">
        <RouterLink
          :to="{ path: '/chat', query: { task: taskId, mode: 'detect' } }"
          class="primary-button"
          >问助手</RouterLink
        ><RouterLink
          :to="{ path: '/recognize', query: { mode: 'detect' } }"
          class="secondary-button"
          >检测另一张</RouterLink
        ><RouterLink to="/mine" class="secondary-button">查看历史记录</RouterLink>
      </div>
    </template>
    <template v-else>
      <div class="service-status" role="status">
        {{ serviceText
        }}<button v-if="!available" class="text-button" @click="connect">重试</button>
      </div>
      <template v-if="taskId">
        <RecognitionResult :key="taskId" :task-id="taskId" :sample-id="resultSampleId" />
        <div class="sample-actions">
          <RouterLink :to="{ path: '/chat', query: { task: taskId } }" class="primary-button"
            >问助手</RouterLink
          ><RouterLink to="/recognize" class="secondary-button">识别另一张</RouterLink
          ><RouterLink to="/mine" class="secondary-button">查看历史记录</RouterLink>
        </div>
      </template>
      <template v-else>
        <div class="recognition-workspace">
          <div class="upload-column">
            <label class="upload-area" :class="{ 'has-image': preview }">
              <img v-if="preview" :src="preview" alt="待识别图片预览" /><template v-else
                ><ImagePlus :size="34" :stroke-width="1.4" /><strong>{{
                  choosing ? '正在加载影像…' : '选择遥感裁片'
                }}</strong
                ><span
                  >PNG / JPEG，最大 8 MB；总像素不超过 4096×4096，最长边不超过 8192</span
                ></template
              >
              <input
                type="file"
                accept="image/png,image/jpeg"
                aria-label="选择待识别图片"
                :disabled="busy"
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
            <p v-if="selectedSampleId" class="sample-caption">编目影像 · 使用已有目标框</p>
            <button
              class="primary-button full-width"
              :disabled="!available || !file || !imageValid || busy || choosing"
              @click="submit"
            >
              <ScanLine :size="18" />{{ busy ? '正在提交…' : '开始识别' }}
            </button>
            <p v-if="message" role="alert" class="notice">{{ message }}</p>
          </div>
          <div class="sample-column">
            <div class="section-heading sample-picker-heading">
              <h2>试用样例</h2>
              <RouterLink to="/atlas#samples">查看图鉴</RouterLink>
            </div>
            <div class="sample-picker">
              <button
                v-for="sample in trialSamples"
                :key="sample.id"
                :disabled="busy"
                @click="useSample(sample.id)"
              >
                <img
                  :src="publicAssetUrl(sample.imageUrl)"
                  :alt="`选择滑坡 ${sample.sourceId}影像`"
                /><span>{{ sample.type }} {{ sample.sourceId }}</span>
              </button>
            </div>
          </div>
        </div>
        <details class="quiet-details">
          <summary>使用说明</summary>
          <p>请使用含单一目标的 CTX 裁片。目录样例来自训练数据，仅用于试用。</p>
        </details>
      </template>
    </template>
  </section>
</template>
<style scoped>
.mode-tabs {
  display: inline-flex;
  gap: 2px;
  margin-block-end: var(--space-md);
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: 999px;
}
.mode-tabs a {
  padding: 0.35em 0.9em;
  border-radius: 999px;
  color: var(--text-secondary);
  font-size: var(--text-sm);
  text-decoration: none;
}
.mode-tabs a.active {
  background: color-mix(in srgb, var(--accent-hover) 16%, transparent);
  color: var(--text-primary, inherit);
}
</style>
