import { toValue, type MaybeRefOrGetter } from 'vue'
import { api, type DocumentFilters } from '@/lib/api'
import { useResource } from './useResource'
import { useSelectedRun } from './useRuns'

/** The library as it stands in the chosen run, because a bank can replace a rule during a run. */
export function useDocuments(filters: MaybeRefOrGetter<DocumentFilters>) {
  const { runId } = useSelectedRun()
  const query = () => ({ ...toValue(filters), run_id: runId.value })
  return useResource((signal) => api.documents.list(query(), signal), { key: () => JSON.stringify(query()) })
}

export function useDocument(documentId: string) {
  return {
    document: useResource((signal) => api.documents.get(documentId, signal)),
    fileUrl: api.documents.fileUrl(documentId),
  }
}
