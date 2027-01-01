import { toValue, type MaybeRefOrGetter } from 'vue'
import { api, type Paging } from '@/lib/api'
import type { NoticeDraft } from '@/lib/types'
import { useAction } from './useAction'
import { useResource } from './useResource'

export function useNotices(paging: MaybeRefOrGetter<Paging>) {
  const notices = useResource((signal) => api.notices.list(toValue(paging), signal), {
    key: () => JSON.stringify(toValue(paging)),
  })

  /** Adds a notice, or replaces the one with this id. */
  const save = useAction(async (draft: NoticeDraft, noticeId: string | null) => {
    await (noticeId ? api.notices.replace(noticeId, draft) : api.notices.create(draft))
    await notices.refresh()
  })
  const remove = useAction(async (noticeId: string) => {
    await api.notices.remove(noticeId)
    await notices.refresh()
  })

  return { notices, save, remove }
}
