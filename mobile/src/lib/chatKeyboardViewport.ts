import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

export function useChatKeyboardViewport(
  shellEl: Ref<HTMLElement | undefined>,
  inputEl: Ref<HTMLInputElement | undefined>,
) {
  const keyboardOpen = ref(false)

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

  onMounted(() => window.visualViewport?.addEventListener('resize', updateKeyboardViewport))
  onBeforeUnmount(() => {
    window.visualViewport?.removeEventListener('resize', updateKeyboardViewport)
    resetKeyboardViewport()
  })
  return { keyboardOpen, updateKeyboardViewport, resetKeyboardViewport }
}
