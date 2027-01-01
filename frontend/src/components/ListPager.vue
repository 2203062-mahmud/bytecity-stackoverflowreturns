<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ total: number; limit: number; offset: number }>()
const emit = defineEmits<{ move: [offset: number] }>()

const last = computed(() => Math.min(props.offset + props.limit, props.total))
</script>

<template>
  <nav v-if="total > limit || offset > 0" class="row" aria-label="Pages">
    <button type="button" :disabled="offset === 0" @click="emit('move', Math.max(0, offset - limit))">Previous</button>
    <span class="soft">{{ offset + 1 }} to {{ last }} of {{ total }}</span>
    <button type="button" :disabled="last >= total" @click="emit('move', offset + limit)">Next</button>
  </nav>
</template>
