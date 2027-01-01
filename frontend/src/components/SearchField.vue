<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ label: string; placeholder: string; value: string | undefined }>()
const emit = defineEmits<{ change: [value: string] }>()
</script>

<template>
  <span class="search">
    <AppIcon name="search" />
    <input type="search" :aria-label="label" :placeholder="placeholder" :value="value" @change="emit('change', ($event.target as HTMLInputElement).value.trim())" />
  </span>
</template>

<style scoped>
.search { position: relative; }
.icon { position: absolute; top: 50%; left: var(--space-12); color: var(--muted); translate: 0 -50%; pointer-events: none; }
input { width: 100%; min-width: 15rem; padding-left: 2.4rem; border-radius: 8px !important; }
input::placeholder { color: var(--muted); opacity: 1; }
</style>
