<script setup lang="ts">
import { computed } from 'vue'
import { labelOf, type Label } from '@/lib/domain'

const props = defineProps<{ labels: Record<string, Label>; value: string }>()
const label = computed(() => labelOf(props.labels, props.value))
</script>

<template>
  <span class="badge" :class="label.tone">{{ label.text }}</span>
</template>
