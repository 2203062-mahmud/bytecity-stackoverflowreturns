<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import AppDialog from './AppDialog.vue'
import FormError from './FormError.vue'
import type { Action } from '@/composables/useAction'
import type { Notice, NoticeDraft } from '@/lib/types'

/** Writes a new notice, or changes `notice`. */
const props = defineProps<{ notice: Notice | null; save: Action<[NoticeDraft, string | null]> }>()
const emit = defineEmits<{ saved: [title: string, isNew: boolean] }>()
const open = defineModel<boolean>('open', { required: true })

const form = reactive({ title: '', body: '', starts_on: '', ends_on: '' })
watch(open, (isOpen) => {
  if (!isOpen) return
  const { title = '', body = '', starts_on, ends_on } = props.notice ?? {}
  Object.assign(form, { title, body, starts_on: starts_on ?? '', ends_on: ends_on ?? '' })
}, { immediate: true })

const isReady = computed(() => !!form.title.trim() && !!form.body.trim())
async function submit() {
  if (!isReady.value) return
  const draft = { title: form.title.trim(), body: form.body.trim(), starts_on: form.starts_on || null, ends_on: form.ends_on || null }
  if (!(await props.save.run(draft, props.notice?.notice_id ?? null))) return
  open.value = false
  emit('saved', draft.title, !props.notice)
}
</script>

<template>
  <AppDialog v-model:open="open" :title="notice ? 'Change notice' : 'Add a notice'" :busy="save.busy">
    <form @submit.prevent="submit">
      <label class="field">Title <input v-model="form.title" required autofocus :disabled="save.busy" /></label>
      <label class="field">What customers should know <textarea v-model="form.body" required rows="6" :disabled="save.busy" /></label>
      <div class="days">
        <label class="field">First day <input v-model="form.starts_on" type="date" :disabled="save.busy" /><small>Optional</small></label>
        <label class="field">Last day <input v-model="form.ends_on" type="date" :min="form.starts_on" :disabled="save.busy" /><small>Optional</small></label>
      </div>
      <FormError v-if="save.error">The notice wasn't saved. {{ save.error.message }}</FormError>
      <div class="buttons">
        <button type="button" :disabled="save.busy" @click="open = false">Cancel</button>
        <button class="primary" :disabled="save.busy || !isReady">{{ save.busy ? 'Saving…' : notice ? 'Save changes' : 'Add notice' }}</button>
      </div>
    </form>
  </AppDialog>
</template>

<style scoped>
form { display: grid; gap: var(--space-16); }
.days { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-16); }
.buttons { display: flex; justify-content: flex-end; gap: var(--space-8); }
</style>
