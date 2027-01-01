<script setup lang="ts">
import { usePendingOfficers } from '@/composables/useAdmin'

const waiting = usePendingOfficers()
</script>

<template>
  <span v-if="waiting" class="badge warn">{{ waiting }} waiting</span>
</template>
