<script setup lang="ts" generic="T">
import { computed } from 'vue'
import type { Resource } from '@/composables/useResource'

/** Shows a resource's data, or why there is none: still loading, failed, or empty. */
const props = defineProps<{
  resource: Resource<T>
  isEmpty?: (data: T) => boolean
  empty?: string
  /** What a 404 means on this page. */
  notFound?: string
}>()
defineSlots<{ default(props: { data: T }): unknown }>()

const message = computed(() => {
  const { error } = props.resource
  return error?.status === 404 && props.notFound ? props.notFound : error?.message
})
</script>

<template>
  <div class="stack">
    <div v-if="resource.error" class="row" role="alert">
      <p class="error">
        {{ message }}
        <template v-if="resource.data !== null">Showing the last answer we got.</template>
      </p>
      <button v-if="resource.error.status !== 404" type="button" :disabled="resource.loading" @click="resource.refresh">
        Try again
      </button>
    </div>
    <p v-else-if="resource.data === null" class="soft" role="status">Loading…</p>
    <template v-if="resource.data !== null">
      <p v-if="isEmpty?.(resource.data)" class="soft">{{ empty ?? 'Nothing here yet.' }}</p>
      <slot v-else :data="resource.data" />
    </template>
  </div>
</template>
