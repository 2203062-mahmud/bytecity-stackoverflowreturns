import { reactive, ref, shallowRef } from 'vue'
import { toApiError, type ApiError } from '@/lib/http'

export interface Action<Args extends unknown[]> {
  readonly busy: boolean
  readonly error: ApiError | null
  /** Resolves to `true` if it worked. A second call while one is running does nothing. */
  run: (...args: Args) => Promise<boolean>
  /** Forgets the last error, for a window that is opened again. */
  clearError: () => void
}

/** A button or form that changes something: tracks whether it's busy and what went wrong. */
export function useAction<Args extends unknown[]>(perform: (...args: Args) => Promise<unknown>): Action<Args> {
  const busy = ref(false)
  const error = shallowRef<ApiError | null>(null)

  async function run(...args: Args): Promise<boolean> {
    if (busy.value) return false
    busy.value = true
    error.value = null
    try {
      await perform(...args)
      return true
    } catch (cause) {
      error.value = toApiError(cause)
      return false
    } finally {
      busy.value = false
    }
  }

  const clearError = () => {
    error.value = null
  }
  return reactive({ busy, error, run, clearError }) as Action<Args>
}
