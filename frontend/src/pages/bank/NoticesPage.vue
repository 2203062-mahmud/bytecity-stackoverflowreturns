<script setup lang="ts">
import { reactive, ref } from 'vue'
import DataState from '@/components/DataState.vue'
import ListPager from '@/components/ListPager.vue'
import { useListQuery } from '@/composables/useListQuery'
import { useNotices } from '@/composables/useNotices'
import type { Paging } from '@/lib/api'
import { dateOnly, dateTime } from '@/lib/format'
import type { Notice } from '@/lib/types'

const { params, setOffset } = useListQuery<Paging>([])
const { notices, save, remove } = useNotices(params)

const emptyForm = () => ({ title: '', body: '', starts_on: '', ends_on: '' })
const form = reactive(emptyForm())
const editing = ref<Notice | null>(null)

function edit(notice: Notice | null) {
  editing.value = notice
  Object.assign(form, emptyForm(), notice && {
    title: notice.title, body: notice.body, starts_on: notice.starts_on ?? '', ends_on: notice.ends_on ?? '',
  })
}

async function submit() {
  const draft = { title: form.title.trim(), body: form.body.trim(), starts_on: form.starts_on || null, ends_on: form.ends_on || null }
  if (await save.run(draft, editing.value?.notice_id ?? null)) edit(null)
}

async function confirmRemove(notice: Notice) {
  if (!window.confirm(`Remove "${notice.title}"? The AI stops using it at once.`)) return
  if ((await remove.run(notice.notice_id)) && editing.value?.notice_id === notice.notice_id) edit(null)
}
</script>

<template>
  <div class="stack">
    <h1>Notices</h1>
    <p class="soft">
      The AI uses these to answer customers' questions, such as opening hours. Changes apply to the next answer. A notice
      can never allow a freeze.
    </p>

    <form class="box form" @submit.prevent="submit">
      <h2>{{ editing ? `Replace "${editing.title}"` : 'Add a notice' }}</h2>
      <label>Title <input v-model="form.title" required /></label>
      <label>Text <textarea v-model="form.body" required /></label>
      <div class="row">
        <label>First day (optional) <input v-model="form.starts_on" type="date" /></label>
        <label>Last day (optional) <input v-model="form.ends_on" type="date" :min="form.starts_on" /></label>
      </div>
      <p v-if="save.error" class="error" role="alert">{{ save.error.message }}</p>
      <div class="row">
        <button class="primary" :disabled="save.busy || !form.title.trim() || !form.body.trim()">
          {{ editing ? 'Replace notice' : 'Add notice' }}
        </button>
        <button v-if="editing" type="button" @click="edit(null)">Cancel</button>
      </div>
    </form>

    <p v-if="remove.error" class="error" role="alert">{{ remove.error.message }}</p>
    <DataState v-slot="{ data }" :resource="notices" :is-empty="(page) => page.total === 0" empty="No notices yet.">
      <article v-for="notice in data.items" :key="notice.notice_id" class="box stack">
        <h2>{{ notice.title }}</h2>
        <p class="text">{{ notice.body }}</p>
        <p class="soft">
          <template v-if="notice.starts_on">From {{ dateOnly(notice.starts_on) }}. </template>
          <template v-if="notice.ends_on">Until {{ dateOnly(notice.ends_on) }}. </template>
          Last changed by {{ notice.updated_by }}, {{ dateTime(notice.updated_at_real) }}.
        </p>
        <div class="row">
          <button type="button" @click="edit(notice)">Replace</button>
          <button type="button" class="danger" :disabled="remove.busy" @click="confirmRemove(notice)">Remove</button>
        </div>
      </article>
      <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
    </DataState>
  </div>
</template>
