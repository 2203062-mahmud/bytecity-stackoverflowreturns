import { readonly, ref } from 'vue'

function matches(query: string) {
  const media = window.matchMedia(query)
  const isMatch = ref(media.matches)
  media.addEventListener('change', (event) => {
    isMatch.value = event.matches
  })
  return readonly(isMatch)
}
const isPhone = matches('(max-width: 639px)')
const isNarrow = matches('(max-width: 1199px)')

/** For parts that are built differently on small screens. What only looks different belongs in CSS. */
export const useScreen = () => ({ isPhone, isNarrow })
