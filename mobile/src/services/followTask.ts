import { recognitionImage } from './recognition'

function delay(signal: AbortSignal, ms: number) {
  return new Promise<void>((resolve) => {
    const finish = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const timer = setTimeout(finish, ms)
    signal.addEventListener('abort', finish, { once: true })
  })
}

export async function followTask<T extends { status: string }>(
  id: string,
  signal: AbortSignal,
  read: (id: string, signal: AbortSignal) => Promise<T>,
  onTask: (task: T) => void,
  onPreview: (url: string) => void,
  onPreviewError: () => void,
) {
  if (signal.aborted) return
  const timeout = () => AbortSignal.any([signal, AbortSignal.timeout(15000)])
  // Fetch the preview once. A slow download must not block status updates.
  void recognitionImage(id, timeout())
    .then((blob) => {
      if (!signal.aborted) onPreview(URL.createObjectURL(blob))
    })
    .catch(() => {
      if (!signal.aborted) onPreviewError()
    })
  let interval = 250
  while (!signal.aborted) {
    const current = await read(id, timeout())
    if (signal.aborted) return
    onTask(current)
    if (current.status === 'completed' || current.status === 'failed') return
    await delay(signal, interval)
    interval = Math.min(1000, interval * 2)
  }
}
