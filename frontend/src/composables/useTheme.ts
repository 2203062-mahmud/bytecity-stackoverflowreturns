import { computed, ref } from 'vue'

type Theme = 'dark' | 'light'

// The page follows the device until the user chooses. index.html applies a saved choice before the first paint.
const root = document.documentElement
const device = window.matchMedia('(prefers-color-scheme: dark)')
const deviceIsDark = ref(device.matches)
const chosen = ref(root.dataset.theme as Theme | undefined)
device.addEventListener('change', (event) => {
  deviceIsDark.value = event.matches
})

const theme = computed<Theme>(() => chosen.value ?? (deviceIsDark.value ? 'dark' : 'light'))

export function useTheme() {
  return {
    theme,
    switchTheme() {
      chosen.value = theme.value === 'dark' ? 'light' : 'dark'
      root.dataset.theme = chosen.value
      try {
        localStorage.setItem('theme', chosen.value)
      } catch {
        // Storage can be blocked. The choice then lasts until the page is closed.
      }
    },
  }
}
