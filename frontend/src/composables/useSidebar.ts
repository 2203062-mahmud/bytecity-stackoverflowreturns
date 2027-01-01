import { computed, ref } from 'vue'
import { useScreen } from './useScreen'

const KEY = 'sidebar'
const SMALL = 'small'

function wasSmall(): boolean {
  try {
    return localStorage.getItem(KEY) === SMALL
  } catch {
    return false
  }
}
const isFolded = ref(wasSmall())

/** The sidebar shows only icons when the user folded it, and always on screens that have no room for more. */
export function useSidebar() {
  const { isNarrow } = useScreen()
  return {
    canFold: computed(() => !isNarrow.value),
    isSmall: computed(() => isNarrow.value || isFolded.value),
    toggleFold() {
      isFolded.value = !isFolded.value
      try {
        if (isFolded.value) localStorage.setItem(KEY, SMALL)
        else localStorage.removeItem(KEY)
      } catch {
        // Storage can be blocked. The choice then lasts until the page is closed.
      }
    },
  }
}
