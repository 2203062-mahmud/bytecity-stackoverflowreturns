import { toValue, type MaybeRefOrGetter } from 'vue'
import { api, type DocumentFilters } from '@/lib/api'
import type { BankDocumentDetail } from '@/lib/types'
import { useResource } from './useResource'
import { useSelectedRun } from './useRuns'

/** The library as it stands in the chosen run, because a bank can replace a rule during a run. */
export function useDocuments(filters: MaybeRefOrGetter<DocumentFilters>) {
  const { runId } = useSelectedRun()
  const query = () => ({ ...toValue(filters), run_id: runId.value })
  return useResource((signal) => api.documents.list(query(), signal), { key: () => JSON.stringify(query()) })
}

/** The list judges by all rules whether a document is in force, so its word counts more than the document's own. */
async function loadDocument(documentId: string, runId: string | null, signal: AbortSignal): Promise<BankDocumentDetail> {
  const [document, list] = await Promise.all([
    api.documents.get(documentId, signal, runId),
    api.documents.list({ q: documentId, run_id: runId, limit: 100 }, signal).catch(() => null),
  ])
  const listed = list?.items.find((one) => one.id === documentId)
  return listed ? { ...document, in_force: listed.in_force, why_not: listed.why_not } : document
}

export function useDocument(documentId: string) {
  const { runId } = useSelectedRun()
  return {
    document: useResource((signal) => loadDocument(documentId, runId.value, signal), { key: () => runId.value }),
    fileUrl: api.documents.fileUrl(documentId),
  }
}
