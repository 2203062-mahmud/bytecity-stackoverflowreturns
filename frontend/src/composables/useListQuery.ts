import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const PAGE_SIZE = 20

/** Filters and page number, kept in the address bar so that reload, back and shared links work. */
export function useListQuery<Filters extends object>(names: (keyof Filters & string)[]) {
  const route = useRoute()
  const router = useRouter()

  const filters = computed(() => {
    const active = names.map((name) => [name, route.query[name]]).filter(([, value]) => typeof value === 'string')
    return Object.fromEntries(active) as Partial<Filters>
  })
  const offset = computed(() => {
    const page = Number(route.query.page)
    return Number.isInteger(page) && page > 1 ? (page - 1) * PAGE_SIZE : 0
  })

  return {
    filters,
    params: computed(() => ({ ...filters.value, limit: PAGE_SIZE, offset: offset.value })),
    setFilter: (name: keyof Filters & string, value: string) =>
      router.replace({ query: { ...route.query, [name]: value || undefined, page: undefined } }),
    setOffset: (next: number) =>
      router.push({ query: { ...route.query, page: next > 0 ? String(next / PAGE_SIZE + 1) : undefined } }),
  }
}
