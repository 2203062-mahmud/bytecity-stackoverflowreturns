import { computed, readonly, ref } from 'vue'

export type ThemeChoice = 'system' | 'light' | 'dark'

// The styles follow the device unless this attribute says otherwise. index.html sets a saved choice before the first paint.
const root = document.documentElement
const choice = ref((root.dataset.theme ?? 'system') as ThemeChoice)
const device = window.matchMedia('(prefers-color-scheme: dark)')
const deviceIsDark = ref(device.matches)
device.addEventListener('change', (event) => {
  deviceIsDark.value = event.matches
})
/** What is on the screen now. */
const isDark = computed(() => (choice.value === 'system' ? deviceIsDark.value : choice.value === 'dark'))

export function useTheme() {
  return {
    choice: readonly(choice),
    isDark,
    chooseTheme(next: ThemeChoice) {
      choice.value = next
      if (next === 'system') delete root.dataset.theme
      else root.dataset.theme = next
      try {
        if (next === 'system') localStorage.removeItem('theme')
        else localStorage.setItem('theme', next)
      } catch {
        // Storage can be blocked. The choice then lasts until the page is closed.
      }
    },
  }
}
