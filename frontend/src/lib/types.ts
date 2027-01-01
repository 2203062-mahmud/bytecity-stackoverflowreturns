/**
 * Response and request shapes from docs/api.md, part A.
 * Optional fields (`?`) are ones the server leaves out when this viewer may not see them (section 8).
 */
import type {
  AccountRole, Attention, BankId, CaseKind, CaseState, Confidence, DecidedBy, DocumentProblem, FailureType,
  FreezeKind, FreezeStatus, LinkReason, OfficerStatus, Outcome, PortalStatus, RunStatus, StepStatus, StepType,
  Verdict,
} from './domain'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface User {
  user_id: string
  name: string
  role: 'ADMIN' | 'OFFICER'
  bank: BankId | null
  status: OfficerStatus
  bank_suspended: boolean
}

export interface Credentials {
  email: string
  password: string
}

export interface SignupRequest extends Credentials {
  name: string
  bank: BankId
}

export interface Officer {
  officer_id: string
  name: string
  email: string
  status: OfficerStatus
  created_at_real: string
}

export interface BankAccess {
  bank: BankId
  name: string
  portal_status: PortalStatus
  connected_in_latest_run: boolean
  open_cases: number
  active_freezes: number
  officers: Officer[]
}

export interface Overview {
  run_id: string
  city_now: string | null
  status: RunStatus
  cases: { open: number; closed: number; unsure: number }
  outcomes: Record<Outcome, number>
  money: { stolen: number; frozen: number; cashed_out: number }
  failures: number
  llm_cost_usd: number
  banks: { bank: BankId; cases: number; frozen: number; last_error_at: string | null }[]
}

export interface Failure {
  id: string
  at: string
  type: FailureType
  bank: BankId | null
  case_id: string | null
  summary: string
  recovered: boolean
  recovery: string | null
}

export interface Costs {
  total_usd: number
  cases_usd: number
  no_case_usd: number
  shared_usd: number
  by_model: { model: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number }[]
  by_case: { case_id: string; city_case_id: string; calls: number; cost_usd: number }[]
}

export interface Run {
  run_id: string
  city_run_id: string
  status: RunStatus
  /** The times are empty until the city starts the run. */
  starts_at: string | null
  ends_at: string | null
  /** The last known city time. It stops when the run ends. */
  city_now: string | null
  seconds_per_minute: number | null
  connected_banks: BankId[]
  case_count: number
}

export interface CaseSummary {
  case_id: string
  city_case_id: string
  kind: CaseKind
  state: CaseState
  outcome: Outcome | null
  opened_at: string
  closed_at: string | null
  caller_bank: BankId
  banks_involved: BankId[]
  amount_stolen: number
  amount_frozen: number
  attention: Attention[]
  attention_reason: string | null
  linked_cases: number
  llm_cost_usd?: number
}

export interface CaseMessage {
  message_id: string
  at: string
  customer_name: string
  text: string
  language: string
}

export interface CaseAccount {
  account: string
  bank: BankId
  masked: boolean
  role: AccountRole
  verdict: Verdict | null
  stolen_received: number
  stolen_left: number
}

export interface Decision {
  decision_id: string
  at: string
  type: string
  /** The account this decision judged. */
  account: string | null
  bank: BankId | null
  verdict: Verdict
  confidence: Confidence
  reason: string
  signals: { name: string; direction: string; detail: string }[]
  innocent_explanation: string | null
  unsure_about: string[]
  documents: { id: string; title: string }[]
  evidence: string[]
  decided_by: DecidedBy
  /** Ids of earlier officer corrections that this decision took into account. */
  corrections_used: string[]
}

export interface Freeze {
  freeze_id: string
  case_id: string
  bank: BankId
  account: string
  amount: number
  kind: FreezeKind
  status: FreezeStatus
  basis: string
  expires_at: string | null
  needs: string[]
}

export interface CaseDetail extends CaseSummary {
  view: 'ADMIN' | 'CALLER_BANK' | 'TRAIL_BANK'
  city_now: string | null
  messages?: CaseMessage[]
  summary?: string
  accounts: CaseAccount[]
  decisions: Decision[]
  corrections: Correction[]
  freezes: Freeze[]
  message_to_caller?: string | null
  report_to_bank?: string | null
}

export interface TimelineStep {
  seq: number
  at: string
  finished_at: string | null
  type: StepType
  title: string
  result: string | null
  status: StepStatus
  decision_id: string | null
  detail: Record<string, unknown> | null
}

export interface MoneyNode {
  id: string
  label: string
  bank: BankId | null
  role: AccountRole | 'CASH'
  stolen_left: number
  frozen: number
}

export interface MoneyEdge {
  from: string
  to: string
  transfer: string
  at: string
  amount: number
  stolen_part: number
}

export interface MoneyMap {
  nodes: MoneyNode[]
  edges: MoneyEdge[]
  totals: { stolen: number; frozen: number; cashed_out: number; at_merchants: number; not_frozen: number }
}

export interface CaseLinks {
  items: { case_id: string; city_case_id: string; reason: LinkReason; account: string; outcome: Outcome | null }[]
  hidden_count: number
}

export interface CorrectionRequest {
  decision_id: string
  correct_verdict: Verdict
  reason: string
}

export interface Correction extends CorrectionRequest {
  correction_id: string
  account: string | null
  created_at_real: string
}

export interface NoticeDraft {
  title: string
  body: string
  starts_on: string | null
  ends_on: string | null
}

export interface Notice extends NoticeDraft {
  notice_id: string
  bank: BankId
  updated_by: string
  updated_at_real: string
}

export interface BankDocument {
  id: string
  issuer: string
  title: string
  effective: string
  format: 'TEXT' | 'PDF'
  in_force: boolean
  why_not: DocumentProblem | null
}

export interface BankDocumentDetail extends BankDocument {
  body: string | null
}
