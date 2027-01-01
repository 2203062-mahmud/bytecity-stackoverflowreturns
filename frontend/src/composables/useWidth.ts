import { onScopeDispose, ref, watch, type Ref } from 'vue'

/** The width of an element in pixels, or `null` until it is on the page. */
export function useWidth(element: Readonly<Ref<HTMLElement | null>>) {
  const width = ref<number | null>(null)
  if (typeof ResizeObserver === 'undefined') return width
  const observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = Math.floor(entry.contentRect.width)
  })
  watch(element, (now, before) => {
    if (before) observer.unobserve(before)
    if (now) {
      width.value = now.clientWidth
      observer.observe(now)
    }
  }, { flush: 'post', immediate: true })
  onScopeDispose(() => observer.disconnect())
  return width
}
