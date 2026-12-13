<script setup lang="ts">
import { computed, ref } from 'vue'
import { atlas } from '../stores/atlas'
import { publicAssetUrl } from '../lib/publicAssets'
import { typeInfo } from '../types'
import type { DetectionExample } from '../lib/detectionExample'

const props = defineProps<{ example: DetectionExample }>()
const catalogType = computed(
  () =>
    atlas.state.catalog.records.find((record) => record.sourceId === props.example.sourceId)?.type,
)
const showBox = ref(true)
const imageReady = ref(false)
</script>

<template>
  <section class="detection-example" aria-labelledby="detection-example-title">
    <div class="example-heading">
      <div>
        <h2 id="detection-example-title">CTX 检测样例</h2>
        <p>滑坡 {{ example.sourceId }} · {{ example.width }}×{{ example.height }} 像素</p>
      </div>
      <span class="status-pill">本机实测</span>
    </div>
    <figure>
      <figcaption>
        <div class="example-result">
          <strong
            >1 个候选 · {{ typeInfo[example.prediction].name }}（{{ example.prediction }}）</strong
          >
          <span v-if="catalogType === example.prediction">类型与编目一致</span>
        </div>
        <button
          class="secondary-button"
          type="button"
          aria-label="检测框"
          :aria-pressed="showBox"
          :disabled="!imageReady"
          @click="showBox = !showBox"
        >
          {{ showBox ? '隐藏检测框' : '显示检测框' }}
        </button>
      </figcaption>
      <div class="example-image">
        <img
          :src="publicAssetUrl(example.imagePath)"
          :width="example.width"
          :height="example.height"
          :alt="`滑坡 ${example.sourceId} 周边的 CTX 影像`"
          decoding="async"
          @load="imageReady = true"
        />
        <svg
          v-if="imageReady && showBox"
          :viewBox="`0 0 ${example.width} ${example.height}`"
          aria-hidden="true"
        >
          <rect
            :x="example.box[0]"
            :y="example.box[1]"
            :width="example.box[2] - example.box[0]"
            :height="example.box[3] - example.box[1]"
            vector-effect="non-scaling-stroke"
          />
        </svg>
      </div>
    </figure>
    <div v-if="$slots.default" class="example-actions">
      <slot />
    </div>
    <a
      class="example-credit"
      href="https://murray-lab.caltech.edu/CTX/"
      target="_blank"
      rel="noopener noreferrer"
    >
      影像 · NASA/JPL/MSSS/The Murray Lab
    </a>
  </section>
</template>

<style scoped>
.detection-example {
  display: grid;
  gap: var(--space-sm);
  min-width: 0;
}
.example-heading,
figcaption,
.example-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.example-heading {
  justify-content: space-between;
}
.example-heading h2,
.example-heading p,
figure {
  margin: 0;
}
.example-heading p,
figcaption span,
.example-credit {
  color: var(--text-secondary);
  font-size: 0.875rem;
}
.example-image {
  position: relative;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-control);
}
.example-image img {
  display: block;
  width: 100%;
  height: auto;
}
.example-image svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.example-image rect {
  fill: none;
  stroke: #ffb27a;
  stroke-width: 2.5;
}
figcaption {
  justify-content: space-between;
  margin-bottom: 8px;
}
.example-result {
  display: grid;
  gap: 2px;
}
</style>
