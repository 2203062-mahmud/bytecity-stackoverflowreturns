<script setup lang="ts" generic="T">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import type { Resource } from '@/composables/useResource'

/** Shows a resource's data, or why there is none: still loading, failed, or empty. */
const props = defineProps<{
  resource: Resource<T>
  isEmpty?: (data: T) => boolean
  empty?: string
  /** What a 404 means on this page. */
  notFound?: string
  /** Something above already says that the answers are old, so don't repeat it. */
  quiet?: boolean
  /** For lists that reach both edges of the page: the messages then bring their own margin. */
  edge?: boolean
}>()
defineSlots<{
  default(props: { data: T }): unknown
  /** The shape of the page while it loads. */
  loading?(): unknown
  /** What to show when there is nothing, if one sentence isn't enough */
  empty?(): unknown
  /** What to show for a 404, if one sentence isn't enough */
  missing?(): unknown
}>()

const failure = computed(() => {
  const { error, data } = props.resource
  if (!error || (props.quiet && data !== null)) return null
  if (error.status === 404 && props.notFound) return { text: props.notFound, canRetry: false }
  const next =
    data !== null ? 'You still see the last answer we got.'
    : error.status === 0 ? 'Check your connection, then try again.'
    : error.status >= 500 ? 'Wait a moment, then try again.'
    : ''
  return { text: `${error.message} ${next}`, canRetry: error.status !== 404 }
})
</script>

<template>
  <div class="data" :class="{ edge }">
    <slot v-if="resource.error?.status === 404 && $slots.missing" name="missing" />
    <div v-else-if="failure" class="failure" :class="{ stale: resource.data !== null }" role="alert">
      <AppIcon name="circle-alert" />
      <p>{{ failure.text }}</p>
      <button v-if="failure.canRetry" type="button" :disabled="resource.loading" @click="resource.refresh">
        {{ resource.loading ? 'Trying…' : 'Try again' }}
      </button>
    </div>
    <div v-else-if="resource.data === null" role="status">
      <span class="unseen">Loading…</span>
      <slot name="loading"><p class="muted" aria-hidden="true">Loading…</p></slot>
    </div>
    <template v-if="resource.data !== null">
      <slot v-if="isEmpty?.(resource.data)" name="empty"><p class="muted">{{ empty ?? 'Nothing here yet.' }}</p></slot>
      <slot v-else :data="resource.data" />
    </template>
  </div>
</template>

<style scoped>
.data { display: grid; }
.edge > .failure { padding: var(--space-24) var(--gutter); max-width: none; }
.edge > .failure.stale { padding-block: var(--space-8); border-top: 0; }
.failure:not(:last-child) { margin-bottom: var(--space-24); }
.edge > .failure { margin-bottom: 0; }
.failure { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8) var(--space-12); max-width: 42rem; }
.failure > p { flex: 1 1 14rem; }
.failure > .icon { color: var(--critical); }
.failure.stale { max-width: none; padding-block: var(--space-8); border-block: 1px solid var(--border); }
@media (max-width: 639px) { .failure > .icon { align-self: flex-start; margin-top: 2px; } }
</style>
