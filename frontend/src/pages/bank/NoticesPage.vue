<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import ListPager from '@/components/ListPager.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import NoticeDialog from '@/components/NoticeDialog.vue'
import PageBand from '@/components/PageBand.vue'
import { useListQuery } from '@/composables/useListQuery'
import { useNotices } from '@/composables/useNotices'
import { useSession } from '@/composables/useSession'
import { useToast } from '@/composables/useToast'
import type { Paging } from '@/lib/api'
import { dateOnly, dateTime } from '@/lib/format'
import type { Notice } from '@/lib/types'

const { params, setOffset } = useListQuery<Paging>([])
const { notices, save, remove } = useNotices(params)
const { say } = useToast()
const { user } = useSession()

const chosen = ref<Notice | null>(null)
const isWriting = ref(false)
const isRemoving = ref(false)

function write(notice: Notice | null) {
  save.clearError()
  chosen.value = notice
  isWriting.value = true
}
function askToRemove(notice: Notice) {
  remove.clearError()
  chosen.value = notice
  isRemoving.value = true
}
const onSaved = (title: string, isNew: boolean) => say(`"${title}" was ${isNew ? 'added' : 'changed'}.`)
async function removeChosen() {
  const notice = chosen.value
  if (!notice || !(await remove.run(notice.notice_id))) return
  isRemoving.value = false
  say(`"${notice.title}" was removed.`)
}

/** The backend may send an id instead of a name. Only your own means something to you. */
function authorOf({ updated_by }: Notice): string {
  if (updated_by === user.value?.user_id) return ' by you'
  return /^[0-9a-f]{8}-/.test(updated_by) ? '' : ` by ${updated_by}`
}
function daysOf({ starts_on, ends_on }: Notice): string {
  if (starts_on && ends_on) return `${dateOnly(starts_on)} to ${dateOnly(ends_on)}`
  if (starts_on) return `From ${dateOnly(starts_on)}`
  return ends_on ? `Until ${dateOnly(ends_on)}` : 'Always'
}
</script>

<template>
  <div>
    <PageBand title="Notices" note="The AI uses these to answer your customers, for example about opening hours. Changes count from the next answer. A notice can never allow a freeze.">
      <template #actions><button type="button" class="primary" @click="write(null)"><AppIcon name="plus" />Add notice</button></template>
    </PageBand>
    <DataState :resource="notices" edge :is-empty="(page) => (page.total ?? page.items.length) === 0">
      <template #loading><ListSkeleton :rows="4" /></template>
      <template #empty><EmptyState title="No notices yet" text="Add one when customers should know something, such as a branch that closes early." /></template>
      <template #default="{ data }">
        <article v-for="notice in data.items" :key="notice.notice_id">
          <div class="days"><span class="muted">Shown</span><strong>{{ daysOf(notice) }}</strong></div>
          <div class="text">
            <h2>{{ notice.title }}</h2>
            <p class="reading as-written">{{ notice.body }}</p>
            <p class="muted">Last changed{{ authorOf(notice) }}, {{ dateTime(notice.updated_at_real) }}</p>
          </div>
          <div class="buttons">
            <button type="button" @click="write(notice)"><AppIcon name="pencil" />Change</button>
            <button type="button" class="danger" @click="askToRemove(notice)"><AppIcon name="trash-2" />Remove</button>
          </div>
        </article>
        <ListPager v-bind="{ total: data.total ?? data.items.length, limit: data.limit ?? data.items.length, offset: data.offset ?? 0 }" @move="setOffset" />
      </template>
    </DataState>

    <NoticeDialog v-model:open="isWriting" :notice="chosen" :save="save" @saved="onSaved" />
    <ConfirmDialog
      v-model:open="isRemoving" title="Remove this notice?" confirm="Remove notice" busy-text="Removing…"
      :busy="remove.busy" :error="remove.error" @confirm="removeChosen"
    >
      <p><strong>{{ chosen?.title }}</strong></p>
      <p>The AI stops using it from its next answer. This can't be undone.</p>
    </ConfirmDialog>
  </div>
</template>

<style scoped>
article { display: grid; grid-template-columns: 11rem 1fr auto; align-items: start; gap: var(--space-12) var(--space-32); padding: var(--space-24) var(--gutter); border-bottom: 1px solid var(--border); }
.days { display: grid; }
.text { display: grid; gap: var(--space-8); overflow-wrap: anywhere; }
h2 { font-size: var(--size-title); }
.buttons { display: flex; gap: var(--space-8); }
@container page (max-width: 899px) {
  article { grid-template-columns: 1fr; }
  .days { display: flex; gap: var(--space-8); order: 1; }
  .buttons { order: 2; }
}
</style>
