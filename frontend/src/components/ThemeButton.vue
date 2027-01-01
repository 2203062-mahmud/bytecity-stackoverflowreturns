<script setup lang="ts">
import { useTheme } from '@/composables/useTheme'

const { theme, switchTheme } = useTheme()
</script>

<template>
  <button type="button" @click="switchTheme">{{ theme === 'dark' ? 'Light mode' : 'Dark mode' }}</button>
</template>
