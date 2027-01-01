<script setup lang="ts">
import type { Label } from '@/lib/domain'

defineProps<{ name: string; options: Record<string, Label>; value: string | undefined }>()
const emit = defineEmits<{ change: [value: string] }>()
</script>

<template>
  <label class="row">
    <span class="soft">{{ name }}</span>
    <select :value="value ?? ''" @change="emit('change', ($event.target as HTMLSelectElement).value)">
      <option value="">All</option>
      <option v-for="(label, option) in options" :key="option" :value="option">{{ label.text }}</option>
    </select>
  </label>
</template>
