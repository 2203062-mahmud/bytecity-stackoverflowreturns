<script setup lang="ts">
import { computed } from 'vue'
import StatusText from './StatusText.vue'
import { timeLeft } from '@/lib/countdown'
import type { Freeze } from '@/lib/types'

const props = defineProps<{ freeze: Freeze; cityNow: string | null }>()
const left = computed(() => timeLeft(props.freeze, props.cityNow))
</script>

<template>
  <StatusText v-if="left" :value="left" />
</template>
