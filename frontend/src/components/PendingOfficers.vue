<script setup lang="ts">
import { usePendingOfficers } from '@/composables/useAdmin'

const waiting = usePendingOfficers()
</script>

<template>
  <span v-if="waiting" class="waiting">{{ waiting }}<span class="unseen"> waiting</span></span>
</template>

<style scoped>
.waiting {
  min-width: 1.25rem; padding-inline: var(--space-4); border-radius: var(--radius-control);
  background: var(--primary); color: var(--on-primary); font-size: var(--size-caption); font-weight: 600; line-height: 1.25rem; text-align: center;
}
</style>
