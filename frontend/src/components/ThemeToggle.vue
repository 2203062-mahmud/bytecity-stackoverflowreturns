<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import { useTheme } from '@/composables/useTheme'

/** Shows the theme you would switch to. Following the device again is in the account menu. */
const { isDark, chooseTheme } = useTheme()
const label = computed(() => (isDark.value ? 'Use light theme' : 'Use dark theme'))
</script>

<template>
  <button type="button" :aria-label="label" :title="label" @click="chooseTheme(isDark ? 'light' : 'dark')">
    <AppIcon :name="isDark ? 'sun' : 'moon'" :size="20" />
  </button>
</template>

<style scoped>
button { width: 2.75rem; height: 2.75rem; padding: 0; background: none; border-color: transparent; }
</style>
