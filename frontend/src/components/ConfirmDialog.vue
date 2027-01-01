<script setup lang="ts">
import AppDialog from './AppDialog.vue'
import FormError from './FormError.vue'
import type { ApiError } from '@/lib/http'

/** Asks before something that is hard to take back. It stays open until the change has worked. */
defineProps<{ title: string; confirm: string; busyText: string; busy: boolean; error: ApiError | null }>()
defineEmits<{ confirm: [] }>()
const open = defineModel<boolean>('open', { required: true })
</script>

<template>
  <AppDialog v-model:open="open" :title="title" :busy="busy">
    <div class="text"><slot /></div>
    <FormError v-if="error">That didn't work. {{ error.message }}</FormError>
    <div class="buttons">
      <button type="button" autofocus :disabled="busy" @click="open = false">Cancel</button>
      <button type="button" class="destructive" :disabled="busy" @click="$emit('confirm')">{{ busy ? busyText : confirm }}</button>
    </div>
  </AppDialog>
</template>

<style scoped>
.text { display: grid; gap: var(--space-8); }
.buttons { display: flex; justify-content: flex-end; gap: var(--space-8); margin-top: var(--space-8); }
@media (max-width: 639px) { .buttons { display: grid; grid-template-columns: 1fr 1fr; } }
</style>
