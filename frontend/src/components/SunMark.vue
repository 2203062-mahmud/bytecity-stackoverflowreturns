<script setup lang="ts">
import { useId } from 'vue'

const { size = 22 } = defineProps<{ size?: number }>()
const stripes = useId()
</script>

<template>
  <svg viewBox="0 0 22 22" :width="size" :height="size" aria-hidden="true">
    <clipPath :id="stripes"><path d="M0 0h22v12H0zM0 13.4h22v2.6H0zM0 17.6h22v1.7H0zM0 20.8h22v1.2H0z" /></clipPath>
    <circle cx="11" cy="11" r="11" :clip-path="`url(#${stripes})`" />
  </svg>
</template>

<style scoped>
svg { flex: none; fill: var(--scene-sun); }
</style>
