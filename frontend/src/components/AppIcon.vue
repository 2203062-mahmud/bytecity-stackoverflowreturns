<script setup lang="ts">
import { ICONS, type IconName } from '@/assets/icons'

/** Always next to words that say the same, so screen readers skip it. The line stays 1.5 pixels thick at any size. */
const { size = 16 } = defineProps<{ name: IconName; size?: number }>()
</script>

<template>
  <svg
    class="icon" viewBox="0 0 24 24" :width="size" :height="size" :stroke-width="(1.5 * 24) / size"
    aria-hidden="true" v-html="ICONS[name]"
  />
</template>

<style>
.icon { flex: none; fill: none; stroke: currentColor; stroke-linecap: round; stroke-linejoin: round; }
</style>
