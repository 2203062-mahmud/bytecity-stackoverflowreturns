<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useDocument } from '@/composables/useDocuments'
import { DOCUMENT_PROBLEM } from '@/lib/domain'
import { dateOnly } from '@/lib/format'

const props = defineProps<{ documentId: string }>()
const { document, fileUrl } = useDocument(props.documentId)
</script>

<template>
  <DataState v-slot="{ data }" :resource="document" not-found="There is no document with this id.">
    <h1>{{ data.title }}</h1>
    <p class="row">
      <span>{{ data.id }}, in force from {{ dateOnly(data.effective) }}</span>
      <StatusBadge v-if="data.why_not" :labels="DOCUMENT_PROBLEM" :value="data.why_not" />
      <a v-if="data.format === 'PDF'" :href="fileUrl" target="_blank" rel="noopener">Open the PDF</a>
    </p>
    <div class="box text">{{ data.body ?? 'The text of this document could not be read. Open the PDF instead.' }}</div>
  </DataState>
</template>
