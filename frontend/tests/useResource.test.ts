import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { useResource } from '@/composables/useResource'
import { ApiError } from '@/lib/http'

const settle = () => vi.advanceTimersByTimeAsync(0)
let scope = effectScope()

beforeEach(() => {
  vi.useFakeTimers()
  scope = effectScope()
})
afterEach(() => {
  scope.stop()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('useResource', () => {
  it('polls after each answer and stops with its page', async () => {
    const load = vi.fn(async () => load.mock.calls.length)
    const resource = scope.run(() => useResource(load, { pollMs: 1000 }))!
    await settle()
    expect(resource.data).toBe(1)
    await vi.advanceTimersByTimeAsync(1000)
    expect(resource.data).toBe(2)
    scope.stop()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(load).toHaveBeenCalledTimes(2)
  })

  it('never lets a slow old answer replace a newer one', async () => {
    const key = ref('slow')
    const load = vi.fn(async () => {
      const mine = key.value
      await new Promise((done) => setTimeout(done, mine === 'slow' ? 500 : 50))
      return mine
    })
    const resource = scope.run(() => useResource(load, { key: () => key.value }))!
    key.value = 'fast'
    await nextTick()
    await vi.advanceTimersByTimeAsync(1000)
    expect(resource.data).toBe('fast')
  })

  it('keeps the last answer and waits longer when the service is down', async () => {
    const load = vi.fn<() => Promise<string>>().mockResolvedValueOnce('good').mockRejectedValue(new ApiError(503, 'SERVER_ERROR', 'Down'))
    const resource = scope.run(() => useResource(load, { pollMs: 1000 }))!
    await settle()
    await vi.advanceTimersByTimeAsync(1000)
    expect(resource).toMatchObject({ data: 'good', error: { status: 503 } })
    await vi.advanceTimersByTimeAsync(1000)
    expect(load).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(1000)
    expect(load).toHaveBeenCalledTimes(3)
  })

  it('drops the data and stops asking once access is refused', async () => {
    const load = vi.fn<() => Promise<string>>().mockResolvedValueOnce('secret').mockRejectedValue(new ApiError(404, 'NOT_FOUND', 'Gone'))
    const resource = scope.run(() => useResource(load, { pollMs: 1000 }))!
    await settle()
    await vi.advanceTimersByTimeAsync(1000)
    expect(resource.data).toBeNull()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(load).toHaveBeenCalledTimes(2)
  })

  it('does not show rows from the old filter when the new one fails', async () => {
    const key = ref('a')
    const load = vi.fn<() => Promise<string>>().mockResolvedValueOnce('rows of a').mockRejectedValue(new ApiError(0, 'NETWORK', 'Down'))
    const resource = scope.run(() => useResource(load, { key: () => key.value }))!
    await settle()
    key.value = 'b'
    await nextTick()
    await settle()
    expect(resource.data).toBeNull()
  })

  it('pauses while the tab is hidden and catches up when it returns', async () => {
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
    const load = vi.fn(async () => 'x')
    scope.run(() => useResource(load, { pollMs: 1000 }))
    await settle()
    hidden.mockReturnValue(true)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(load).toHaveBeenCalledTimes(1)
    hidden.mockReturnValue(false)
    document.dispatchEvent(new Event('visibilitychange'))
    await settle()
    expect(load).toHaveBeenCalledTimes(2)
  })
})
