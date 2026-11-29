<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { LoaderCircle, MapPin, ScanLine, Send, Sparkles } from '@lucide/vue'
import AssistantMarkdown from '../components/AssistantMarkdown.vue'
import ChatModelSettings from '../components/ChatModelSettings.vue'
import SlideCard from '../components/SlideCard.vue'
import { isChatWebLink } from '../lib/chatMarkdown'
import { fetchCapabilities } from '../services/api'
import type { AgentAction } from '../services/api'
import { chat } from '../stores/chat'
const router = useRouter()
const draft = ref('')
const agentReady = ref<boolean | null>(null)
const shellEl = ref<HTMLElement>()
const scrollEl = ref<HTMLElement>()
const inputEl = ref<HTMLInputElement>()
const keyboardOpen = ref(false)
const thread = computed(() => chat.state.thread)
const busy = computed(() => chat.state.busy)
const error = computed(() => chat.state.error)
const modelStatus = computed(() => chat.state.model?.model ?? statusText())
onMounted(async () => {
  window.visualViewport?.addEventListener('resize', updateKeyboardViewport)
  await scrollToEnd()
  try {
    const capabilities = await fetchCapabilities()
    agentReady.value = capabilities?.agent?.available ?? null
  } catch {
    agentReady.value = null
  }
})
onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener('resize', updateKeyboardViewport)
  resetKeyboardViewport()
})
function resetKeyboardViewport() {
  keyboardOpen.value = false
  shellEl.value?.closest<HTMLElement>('.app-shell')?.style.removeProperty('--chat-viewport-height')
}
function updateKeyboardViewport() {
  const viewport = window.visualViewport
  if (
    !viewport ||
    document.activeElement !== inputEl.value ||
    viewport.scale !== 1 ||
    window.innerHeight - viewport.height < 96
  ) {
    resetKeyboardViewport()
    return
  }
  keyboardOpen.value = true
  shellEl.value
    ?.closest<HTMLElement>('.app-shell')
    ?.style.setProperty('--chat-viewport-height', `${Math.floor(viewport.height)}px`)
}
async function scrollToEnd() {
  await nextTick()
  const element = scrollEl.value
  if (element) element.scrollTop = element.scrollHeight
}
async function send() {
  const text = draft.value.trim()
  if (!text || chat.state.busy) return
  draft.value = ''
  await scrollToEnd()
  await chat.send(text)
  await scrollToEnd()
}
function resetThread() {
  if (chat.state.busy) return
  chat.reset()
  draft.value = ''
  scrollToEnd()
}
function runAction(action: AgentAction) {
  if (action.type === 'locate' && action.slideId) {
    router.push({ path: '/', query: { focus: action.slideId } })
  } else if (action.type === 'open_recognize') {
    router.push('/recognize')
  } else if (action.type === 'open_task' && action.taskId) {
    router.push({ path: '/recognize', query: { task: action.taskId } })
  }
}
function statusText() {
  if (agentReady.value === true) return '内置助手已连接'
  if (agentReady.value === false) return '内置模型未配置'
  return '内置助手未连接'
}
</script>
<template>
  <section ref="shellEl" class="chat-shell" :class="{ 'keyboard-open': keyboardOpen }">
    <div class="chat-top">
      <div class="chat-title">
        <span class="eyebrow">MARS ASSISTANT</span>
        <h1>滑坡助手</h1>
        <p class="chat-model-status" :title="modelStatus">{{ modelStatus }}</p>
      </div>
      <div class="chat-actions">
        <ChatModelSettings />
        <button class="text-button" type="button" :disabled="busy" @click="resetThread">
          新建对话
        </button>
      </div>
    </div>
    <div ref="scrollEl" class="chat-thread">
      <template v-for="(message, index) in thread" :key="index">
        <div class="bubble" :class="message.role">
          <AssistantMarkdown v-if="message.role === 'assistant'" :content="message.content" />
          <p v-else>{{ message.content }}</p>
        </div>
        <div v-if="message.citations?.length" class="citation-list">
          <a
            v-for="citation in message.citations"
            :key="citation.refId"
            :href="isChatWebLink(citation.url) ? citation.url : undefined"
            :class="{ disabled: !isChatWebLink(citation.url) }"
            target="_blank"
            rel="noopener noreferrer"
          >
            <Sparkles :size="13" />{{ citation.title }}
          </a>
        </div>
        <div v-if="message.records?.length" class="chat-records">
          <SlideCard v-for="record in message.records" :key="record.id" :slide="record" />
        </div>
        <div v-if="message.actions?.length" class="action-row">
          <button
            v-for="(action, actionIndex) in message.actions"
            :key="actionIndex"
            class="action-chip"
            @click="runAction(action)"
          >
            <MapPin v-if="action.type === 'locate'" :size="14" />
            <ScanLine v-else :size="14" />
            {{
              action.type === 'locate'
                ? '在地图上定位'
                : action.type === 'open_recognize'
                  ? '去识别'
                  : '打开任务'
            }}
          </button>
        </div>
      </template>
      <div
        v-if="busy && thread[thread.length - 1]?.role === 'user'"
        class="bubble assistant typing"
      >
        <LoaderCircle :size="16" class="spin" />
      </div>
    </div>
    <p v-if="error" class="chat-error" role="alert">{{ error }}</p>
    <form class="chat-input" @submit.prevent="send">
      <input
        ref="inputEl"
        v-model="draft"
        placeholder="问问滑坡目录、统计、类型资料……"
        aria-label="向助手提问"
        enterkeyhint="send"
        :disabled="busy"
        @focus="updateKeyboardViewport"
        @blur="resetKeyboardViewport"
      />
      <button type="submit" class="send-btn" :disabled="!draft.trim() || busy" aria-label="发送">
        <Send :size="17" />
      </button>
    </form>
  </section>
</template>
<style scoped>
:global(.app-shell:has(.chat-shell)) {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: var(--chat-viewport-height, 100dvh);
  overflow: hidden;
}
:global(.app-shell:has(.chat-shell) > :not(#main-content)) {
  flex-shrink: 0;
}
:global(.app-shell:has(.chat-shell) > #main-content) {
  flex: 1;
  min-width: 0;
  min-height: 0;
  padding-bottom: 0;
}
:global(.app-shell:has(.chat-shell) > .bottom-nav) {
  position: static;
  width: 100%;
  transform: none;
}
:global(.app-shell:has(.chat-shell.keyboard-open) > .bottom-nav) {
  display: none;
}
.chat-shell {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 920px;
  margin: 0 auto;
  height: 100%;
  padding: clamp(12px, 2.5dvh, 28px) var(--gutter) 0;
}
.chat-top {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-sm);
  margin-bottom: var(--space-sm);
  flex-shrink: 0;
}
.chat-actions {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  flex-shrink: 0;
}
.chat-actions .text-button {
  min-height: 44px;
}
.chat-actions .text-button:disabled {
  color: var(--muted);
  cursor: not-allowed;
}
.chat-top h1 {
  font-size: 26px;
  font-weight: 450;
  margin: 6px 0 0;
}
.chat-title {
  min-width: 0;
}
.chat-model-status {
  margin-top: 4px;
  overflow: hidden;
  color: var(--muted);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chat-thread {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior-y: contain;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 4px 2px 12px;
}
.chat-thread > * {
  flex-shrink: 0;
}
.bubble {
  max-width: 84%;
  padding: 11px 14px;
  border-radius: 14px;
}
.bubble p {
  font-size: 13px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.bubble.user {
  align-self: flex-end;
  background: var(--accent);
  color: #091321;
  border-bottom-right-radius: 5px;
}
.bubble.assistant {
  align-self: flex-start;
  background: var(--surface);
  border: 1px solid var(--line);
  border-bottom-left-radius: 5px;
}
.typing {
  display: flex;
}
.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.citation-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-self: flex-start;
  max-width: 84%;
  padding-left: 6px;
}
.citation-list a {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-size: 11px;
  color: var(--accent);
}
.citation-list a.disabled {
  color: var(--muted);
  pointer-events: none;
}
.chat-records {
  display: grid;
  gap: 10px;
  align-self: stretch;
}
.action-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-self: flex-start;
}
.action-chip {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 8px 13px;
  border: 1px solid var(--selected-border);
  border-radius: 20px;
  background: var(--selected-bg);
  font-size: 11px;
  color: var(--text);
}
.chat-error {
  font-size: 12px;
  color: #e8a99f;
  margin: 0 0 8px;
}
.chat-input {
  display: flex;
  flex-shrink: 0;
  gap: var(--space-sm);
  align-items: center;
  padding: var(--space-sm) 0;
  border-top: 1px solid var(--line);
}
.chat-input input {
  flex: 1;
  min-width: 0;
  height: 48px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 0 var(--space-md);
  color: var(--text);
  font-size: var(--text-md);
}
.chat-input input:focus {
  border-color: var(--accent);
}
.send-btn {
  width: 48px;
  height: 48px;
  border-radius: 8px;
  background: var(--accent);
  color: var(--color-accent-ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
@media (max-width: 600px) {
  .chat-input {
    gap: var(--space-xs);
    padding-block: var(--space-xs);
  }
  .chat-input input {
    padding-inline: var(--space-sm);
  }
  .bubble {
    max-width: 94%;
  }
}
@media (max-width: 360px) {
  .chat-top {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .chat-actions {
    margin-inline-start: auto;
  }
}
.keyboard-open .chat-input {
  padding-bottom: max(var(--space-xs), var(--safe-bottom));
}
.chat-actions :deep(.model-settings) {
  margin: auto;
  max-width: calc(100% - 32px);
}
@media (max-width: 360px) {
  .chat-actions :deep(.model-settings) {
    padding: var(--space-md);
  }
}
</style>
