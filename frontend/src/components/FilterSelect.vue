<script setup lang="ts">
import type { Label } from '@/lib/domain'

defineProps<{ name: string; options: Record<string, Label>; value: string | undefined }>()
const emit = defineEmits<{ change: [value: string] }>()
</script>

<template>
  <select :aria-label="name" :class="{ chosen: value }" :value="value ?? ''" @change="emit('change', ($event.target as HTMLSelectElement).value)">
    <option value="">Any {{ name.toLowerCase() }}</option>
    <option v-for="(label, option) in options" :key="option" :value="option">{{ label.text }}</option>
  </select>
</template>

<style scoped>
.chosen { border-color: var(--primary); color: var(--primary); font-weight: 600; }
option { color: var(--text); font-weight: 400; }
</style>
