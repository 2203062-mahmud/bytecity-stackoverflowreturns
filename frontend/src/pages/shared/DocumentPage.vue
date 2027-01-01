<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import DataState from '@/components/DataState.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useDocument } from '@/composables/useDocuments'
import { usePanel } from '@/composables/usePanel'
import { DOCUMENT_PROBLEM, ISSUER_NAMES } from '@/lib/domain'
import { dateOnly } from '@/lib/format'

const props = defineProps<{ documentId: string }>()
const { document, fileUrl } = useDocument(props.documentId)
const { documentsPath } = usePanel()
</script>

<template>
  <div>
    <h1 v-if="!document.data" class="unseen">Bank document</h1>
    <p class="crumb"><RouterLink :to="documentsPath"><AppIcon name="arrow-left" />All documents</RouterLink></p>
    <DataState :resource="document" edge not-found="There is no document with this number. It may belong to another run.">
      <template #loading><ListSkeleton :rows="3" /></template>
      <template #default="{ data }">
        <PageBand :title="data.title">
          <template #actions>
            <a v-if="data.format === 'PDF'" class="button" :href="fileUrl" target="_blank" rel="noopener"><AppIcon name="external-link" />Open the PDF</a>
          </template>
          <dl>
            <div><dt>Number</dt><dd>{{ data.id }}</dd></div>
            <div><dt>Issuer</dt><dd>{{ ISSUER_NAMES[data.issuer] ?? data.issuer }}</dd></div>
            <div><dt>In force from</dt><dd>{{ dateOnly(data.effective) }}</dd></div>
            <div>
              <dt>Status</dt>
              <dd><StatusText v-if="data.why_not" :labels="DOCUMENT_PROBLEM" :value="data.why_not" /><template v-else>{{ data.in_force ? 'In force' : 'Not in force' }}</template></dd>
            </div>
          </dl>
        </PageBand>
        <p v-if="data.body" class="reading as-written">{{ data.body }}</p>
        <p v-else class="reading muted">The text of this document could not be read. Open the PDF instead.</p>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.crumb { padding: var(--space-16) var(--gutter) 0; background: var(--band); }
.crumb a { display: inline-flex; align-items: center; gap: var(--space-4); text-decoration: none; }
.crumb a:hover { text-decoration: underline; }
.button { display: inline-flex; align-items: center; gap: var(--space-8); min-height: var(--control-height); padding-inline: var(--space-16); background: var(--primary); border-radius: var(--radius-control); color: var(--on-primary); font-weight: 600; text-decoration: none; }
.button:hover { background: var(--primary-hover); color: var(--on-primary); }
dl { display: flex; flex-wrap: wrap; gap: var(--space-12) var(--space-48); }
dt { color: var(--muted); font-size: var(--size-small); }
dd { font-weight: 600; }
.reading { box-sizing: content-box; padding: var(--space-32) var(--gutter) var(--space-64); line-height: 1.65; }
</style>
