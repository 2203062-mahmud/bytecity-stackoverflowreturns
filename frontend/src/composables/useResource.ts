import { onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { toApiError, type ApiError } from '@/lib/http'

/** How often pages ask again, in milliseconds. */
export const POLL = { live: 2_000, calm: 5_000, rare: 10_000 } as const
const MAX_WAIT_MS = 30_000

export interface Resource<T> {
  readonly data: T | null
  /** Set together with `data` when a refresh failed but the last good answer is still shown. */
  readonly error: ApiError | null
  readonly loading: boolean
  refresh: () => Promise<void>
}

interface Options {
  /** What the data depends on. When it changes, we load again. */
  key?: () => unknown
  /** Ask again this long after each answer. Leave out to load once. */
  pollMs?: number | (() => number)
}

/**
 * Loads data, keeps it fresh and cleans up after itself. An older, slower answer never replaces a
 * newer one, and polling pauses while the browser tab is hidden.
 */
export function useResource<T>(
  load: (signal: AbortSignal, previous: T | null) => Promise<T>,
  { key, pollMs }: Options = {},
): Resource<T> {
  const data = shallowRef<T | null>(null)
  const error = shallowRef<ApiError | null>(null)
  const loading = ref(false)

  let current: AbortController | null = null
  let timer: ReturnType<typeof setTimeout> | undefined
  let failures = 0
  let dataIsForOldKey = false

  async function refresh(): Promise<void> {
    clearTimeout(timer)
    current?.abort()
    const mine = (current = new AbortController())
    loading.value = true
    try {
      const answer = await load(mine.signal, dataIsForOldKey ? null : data.value)
      if (mine !== current) return
      data.value = answer
      error.value = null
      failures = 0
      dataIsForOldKey = false
    } catch (cause) {
      if (mine !== current) return
      error.value = toApiError(cause)
      failures += 1
      // Never keep showing data that was refused, or that belongs to another filter.
      if (error.value.isFinal || dataIsForOldKey) data.value = null
    }
    loading.value = false
    scheduleNext()
  }

  function scheduleNext(): void {
    if (pollMs === undefined || error.value?.isFinal) return
    const wait = typeof pollMs === 'function' ? pollMs() : pollMs
    timer = setTimeout(() => {
      if (!document.hidden) void refresh()
    }, Math.min(wait * 2 ** failures, MAX_WAIT_MS))
  }

  function onVisibilityChange(): void {
    if (!document.hidden && !error.value?.isFinal) void refresh()
  }

  if (key) {
    watch(key, () => {
      dataIsForOldKey = true
      failures = 0
      void refresh()
    })
  }
  if (pollMs !== undefined) document.addEventListener('visibilitychange', onVisibilityChange)
  onScopeDispose(() => {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    clearTimeout(timer)
    current?.abort()
    current = null
  })

  void refresh()
  return reactive({ data, error, loading, refresh }) as Resource<T>
}
