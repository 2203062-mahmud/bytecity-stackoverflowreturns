<script setup lang="ts">
import { computed } from 'vue'
import SelectMenu, { type Option } from './SelectMenu.vue'
import type { Label } from '@/lib/domain'

const props = defineProps<{ name: string; options: Record<string, Label>; value: string | undefined }>()
const emit = defineEmits<{ change: [value: string] }>()
const choices = computed<Option[]>(() => [
  { value: '', text: 'Any' },
  ...Object.entries(props.options).map(([value, { text, tone }]) => ({ value, text, tone })),
])
</script>

<template>
  <SelectMenu :label="name" show-label :options="choices" :is-set="!!value" :model-value="value ?? ''" @update:model-value="emit('change', $event)" />
</template>
