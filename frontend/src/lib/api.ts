/** The endpoints in docs/api.md, part A. Only composables import this file. A case already carries its corrections. */
import type { Attention, BankId, CaseStateFilter, FailureType, FreezeStatus, Outcome } from './domain'
import { request, type Query } from './http'
import type {
  BankAccess, BankDocument, BankDocumentDetail, CaseDetail, CaseLinks, CaseSummary, Correction, CorrectionRequest,
  Costs, Credentials, Failure, Freeze, MoneyMap, Notice, NoticeDraft, Overview, Page, Run, SignupRequest, TimelineStep, User,
} from './types'

export interface Paging extends Query {
  limit?: number
  offset?: number
}
export interface RunFilter extends Query {
  run_id?: string | null
}
export interface CaseFilters extends Paging, RunFilter {
  state?: CaseStateFilter
  attention?: Attention
  outcome?: Outcome
  /** Admin only. The server always limits officers to their own bank. */
  bank?: BankId
}
export interface FreezeFilters extends Paging, RunFilter {
  status?: FreezeStatus
}
export interface FailureFilters extends Paging, RunFilter {
  type?: FailureType
}
export interface DocumentFilters extends Paging, RunFilter {
  issuer?: string
  in_force?: string
  q?: string
}

const get = <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>('GET', path, { query, signal })
const post = <T>(path: string, body?: unknown) => request<T>('POST', path, { body })
const id = encodeURIComponent

export const api = {
  auth: {
    me: () => get<User>('/api/auth/me'),
    login: (body: Credentials) => post<User>('/api/auth/login', body),
    signup: (body: SignupRequest) => post<{ officer_id: string; status: 'PENDING' }>('/api/auth/signup', body),
    logout: () => post<void>('/api/auth/logout'),
  },
  admin: {
    banks: (signal?: AbortSignal) => get<{ items: BankAccess[] }>('/api/admin/banks', {}, signal),
    approveOfficer: (officer: string) => post<BankAccess>(`/api/admin/officers/${id(officer)}/approve`),
    rejectOfficer: (officer: string) => post<BankAccess>(`/api/admin/officers/${id(officer)}/reject`),
    suspendBank: (bank: BankId) => post<BankAccess>(`/api/admin/banks/${bank}/suspend`),
    reinstateBank: (bank: BankId) => post<BankAccess>(`/api/admin/banks/${bank}/reinstate`),
    overview: (query: RunFilter, signal?: AbortSignal) => get<Overview>('/api/admin/overview', query, signal),
    failures: (query: FailureFilters, signal?: AbortSignal) => get<Page<Failure>>('/api/admin/failures', query, signal),
    costs: (query: RunFilter, signal?: AbortSignal) => get<Costs>('/api/admin/costs', query, signal),
  },
  runs: {
    list: (query: Paging, signal?: AbortSignal) => get<Page<Run>>('/api/runs', query, signal),
  },
  cases: {
    list: (query: CaseFilters, signal?: AbortSignal) => get<Page<CaseSummary>>('/api/cases', query, signal),
    get: (caseId: string, signal?: AbortSignal) => get<CaseDetail>(`/api/cases/${id(caseId)}`, {}, signal),
    timeline: (caseId: string, after: number, signal?: AbortSignal) =>
      get<{ items: TimelineStep[] }>(`/api/cases/${id(caseId)}/timeline`, { after: after || undefined }, signal),
    moneyMap: (caseId: string, signal?: AbortSignal) => get<MoneyMap>(`/api/cases/${id(caseId)}/money-map`, {}, signal),
    links: (caseId: string, signal?: AbortSignal) => get<CaseLinks>(`/api/cases/${id(caseId)}/links`, {}, signal),
    correct: (caseId: string, body: CorrectionRequest) => post<Correction>(`/api/cases/${id(caseId)}/corrections`, body),
  },
  freezes: {
    list: (query: FreezeFilters, signal?: AbortSignal) => get<Page<Freeze>>('/api/freezes', query, signal),
  },
  notices: {
    list: (query: Paging, signal?: AbortSignal) => get<Page<Notice>>('/api/notices', query, signal),
    create: (body: NoticeDraft) => post<Notice>('/api/notices', body),
    replace: (notice: string, body: NoticeDraft) => request<Notice>('PUT', `/api/notices/${id(notice)}`, { body }),
    remove: (notice: string) => request<void>('DELETE', `/api/notices/${id(notice)}`),
  },
  documents: {
    list: (query: DocumentFilters, signal?: AbortSignal) => get<Page<BankDocument>>('/api/documents', query, signal),
    get: (document: string, signal?: AbortSignal, run_id?: string | null) =>
      get<BankDocumentDetail>(`/api/documents/${id(document)}`, { run_id }, signal),
    fileUrl: (document: string) => `/api/documents/${id(document)}/file`,
  },
}
