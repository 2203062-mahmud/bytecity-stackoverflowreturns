import { computed } from 'vue'
import { BANK_NAMES } from '@/lib/domain'
import { useSession } from './useSession'

/** Which panel the user is in. Both panels share the case, freeze and document pages. */
export function usePanel() {
  const { user } = useSession()
  const isAdmin = computed(() => user.value?.role === 'ADMIN')
  const base = computed(() => (isAdmin.value ? '/admin' : '/bank'))

  return {
    isAdmin,
    title: computed(() => (isAdmin.value || !user.value?.bank ? 'Admin panel' : BANK_NAMES[user.value.bank])),
    casesPath: computed(() => `${base.value}/cases`),
    documentsPath: computed(() => `${base.value}/documents`),
    casePath: (caseId: string) => `${base.value}/cases/${encodeURIComponent(caseId)}`,
    documentPath: (documentId: string) => `${base.value}/documents/${encodeURIComponent(documentId)}`,
  }
}
