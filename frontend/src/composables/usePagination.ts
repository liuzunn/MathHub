import { ref, type Ref } from 'vue'

export type PageEnvelope<T> = {
  items: T[]
  total: number
  page: number
  size: number
}

export type PageRequestContext = {
  page: number
  size: number
  signal: AbortSignal
}

export type PageFetcher<T> = (request: PageRequestContext) => Promise<PageEnvelope<T>>

export type PaginationState<T> = {
  items: Ref<T[]>
  total: Ref<number>
  page: Ref<number>
  size: Ref<number>
  loading: Ref<boolean>
  error: Ref<string>
  load: (targetPage?: number) => Promise<void>
  goTo: (targetPage: number) => Promise<void>
  next: () => Promise<void>
  prev: () => Promise<void>
  reset: () => void
  dispose: () => void
}

/**
 * Offset pagination with abort-on-new-request semantics. A stale response is discarded even if
 * the transport ignores the AbortSignal, so rapid page clicks cannot overwrite newer data.
 */
export function usePagination<T>(fetcher: PageFetcher<T>, options: { size?: number } = {}): PaginationState<T> {
  const items = ref<T[]>([]) as Ref<T[]>
  const total = ref(0)
  const page = ref(0)
  const size = ref(options.size ?? 20)
  const loading = ref(false)
  const error = ref('')
  let controller: AbortController | null = null
  let requestId = 0
  let disposed = false

  async function load(targetPage = page.value) {
    if (targetPage < 0) return
    const id = ++requestId
    controller?.abort()
    const active = new AbortController()
    controller = active
    loading.value = true
    error.value = ''
    try {
      const result = await fetcher({ page: targetPage, size: size.value, signal: active.signal })
      if (id !== requestId || disposed) return
      items.value = result.items
      total.value = result.total
      page.value = result.page
      size.value = result.size
    } catch (cause) {
      if (active.signal.aborted || id !== requestId || disposed) return
      items.value = []
      error.value = cause instanceof Error ? cause.message : '列表加载失败，请稍后重试。'
    } finally {
      if (id === requestId) loading.value = false
    }
  }

  async function goTo(targetPage: number) {
    if (!Number.isInteger(targetPage) || targetPage < 0) return
    await load(targetPage)
  }

  async function next() {
    if ((page.value + 1) * size.value < total.value) await load(page.value + 1)
  }

  async function prev() {
    if (page.value > 0) await load(page.value - 1)
  }

  function reset() {
    requestId += 1
    controller?.abort()
    controller = null
    page.value = 0
    total.value = 0
    items.value = []
    error.value = ''
    loading.value = false
  }

  function dispose() {
    disposed = true
    requestId += 1
    controller?.abort()
    controller = null
  }

  return { items, total, page, size, loading, error, load, goTo, next, prev, reset, dispose }
}
