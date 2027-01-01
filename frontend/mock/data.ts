/** Invented sample data, in the shapes of docs/api.md. Development and tests only: never part of the build. */
import { BANK_IDS, BANK_NAMES, type BankId } from '../src/lib/domain.ts'
import type {
  BankAccess, BankDocumentDetail, CaseDetail, Costs, Failure, MoneyMap, Notice, Overview, Run, TimelineStep, User,
} from '../src/lib/types.ts'

const at = (time: string) => `2027-01-01T${time}:00+06:00`

export const RUN: Run = {
  run_id: 'run-1', city_run_id: 'R-1', status: 'RUNNING', starts_at: at('22:50'), ends_at: at('23:55'),
  city_now: at('23:40'), seconds_per_minute: 9,
  connected_banks: ['BCB', 'DOEL', 'NEON', 'OHB'], case_count: 3,
}

const officer = (id: string, name: string, bank: BankId, status: User['status']): User => ({
  user_id: id, name, role: 'OFFICER', bank, status, bank_suspended: false,
})
/** Sign in with any of these emails and any password. */
export const USERS: Record<string, User> = {
  'admin@example.com': { user_id: 'u-0', name: 'Sample Admin', role: 'ADMIN', bank: null, status: 'APPROVED', bank_suspended: false },
  'bcb@example.com': officer('u-1', 'Sample Officer, BCB', 'BCB', 'APPROVED'),
  'neon@example.com': officer('u-2', 'Sample Officer, Neon', 'NEON', 'APPROVED'),
  'pending@example.com': officer('u-3', 'Sample Applicant', 'OHB', 'PENDING'),
}

export interface MockCase {
  detail: CaseDetail
  steps: TimelineStep[]
  map: MoneyMap
}

const noMoney: MoneyMap = {
  nodes: [], edges: [], totals: { stolen: 0, frozen: 0, cashed_out: 0, at_merchants: 0, not_frozen: 0 },
}
const step = (seq: number, time: string, type: TimelineStep['type'], title: string, more: Partial<TimelineStep> = {}): TimelineStep => ({
  seq, at: at(time), finished_at: at(time), type, title, result: null, status: 'DONE', decision_id: null, detail: null, ...more,
})

export const CASES: MockCase[] = [
  {
    detail: {
      case_id: 'case-1', city_case_id: 'K-1', kind: 'THEFT', state: 'MONITORING', outcome: null,
      opened_at: at('23:10'), closed_at: null, caller_bank: 'BCB', banks_involved: ['BCB', 'DOEL', 'NEON'],
      amount_stolen: 85000, amount_frozen: 50000, attention: ['URGENT'],
      attention_reason: 'A temporary freeze ends soon', linked_cases: 1, llm_cost_usd: 0.0102,
      view: 'ADMIN', city_now: RUN.city_now, corrections: [],
      messages: [{
        message_id: 'MSG-1', at: at('23:10'), customer_name: 'Sample Customer', language: 'BANGLISH',
        text: 'bhai amar account theke 85 hajar taka chole gese!!',
      }],
      summary: 'The caller says 85,000 Tk left the account without permission.',
      accounts: [
        { account: 'BC-1001', bank: 'BCB', masked: false, role: 'VICTIM', verdict: null, stolen_received: 0, stolen_left: 0 },
        { account: 'NB-4001', bank: 'NEON', masked: false, role: 'RECEIVER', verdict: 'INVOLVED', stolen_received: 85000, stolen_left: 50000 },
        { account: 'DW-2001', bank: 'DOEL', masked: false, role: 'PASS_THROUGH', verdict: 'UNCLEAR', stolen_received: 35000, stolen_left: 15000 },
      ],
      decisions: [{
        decision_id: 'decision-1', at: at('23:12'), type: 'FREEZE', account: 'NB-4001', bank: 'NEON', verdict: 'INVOLVED', confidence: 'HIGH',
        reason: '85,000 Tk arrived and 35,000 Tk left within 4 minutes. Two other first-time senders paid the account tonight.',
        signals: [
          { name: 'FAST_PASS_THROUGH', direction: 'SUSPICIOUS', detail: '41% left in 4 minutes' },
          { name: 'FIRST_TIME_SENDERS', direction: 'SUSPICIOUS', detail: '3 tonight' },
        ],
        innocent_explanation: 'None found that fits the records', unsure_about: ['Who controls the account'],
        documents: [{ id: 'NB-C14', title: 'Circular 14: Temporary freezes' }], evidence: ['TX-1001', 'ST-1'],
        decided_by: 'CODE', corrections_used: [],
      }],
      freezes: [{
        freeze_id: 'FZ-1', case_id: 'case-1', bank: 'NEON', account: 'NB-4001', amount: 50000, kind: 'TEMPORARY',
        status: 'ACTIVE', basis: 'NB-C14', expires_at: at('23:48'), needs: ['POLICE_REPORT'],
      }],
      message_to_caller: null, report_to_bank: null,
    },
    steps: [
      step(1, '23:10', 'MESSAGE', 'A customer reported a theft'),
      step(2, '23:10', 'LOOKUP', 'Looked up transfer TX-1001', { result: '85,000 Tk to Neon Bank' }),
      step(3, '23:12', 'DECISION', 'The Neon account is involved', { decision_id: 'decision-1' }),
      step(4, '23:12', 'ACTION', 'Asked Neon Bank to freeze 50,000 Tk', {
        finished_at: at('23:18'), result: 'Accepted, temporary', decision_id: 'decision-1',
        detail: { action_type: 'REQUEST_FREEZE', basis: 'NB-C14', evidence: ['TX-1001', 'ST-1'] },
      }),
      step(5, '23:19', 'ACTION', 'Asked the caller for a police report', { finished_at: null, status: 'PENDING' }),
    ],
    map: {
      nodes: [
        { id: 'n1', label: 'BC-1001', bank: 'BCB', role: 'VICTIM', stolen_left: 0, frozen: 0 },
        { id: 'n2', label: 'NB-4001', bank: 'NEON', role: 'RECEIVER', stolen_left: 50000, frozen: 50000 },
        { id: 'n3', label: 'DW-2001', bank: 'DOEL', role: 'PASS_THROUGH', stolen_left: 15000, frozen: 0 },
        { id: 'cash', label: 'Cash', bank: null, role: 'CASH', stolen_left: 0, frozen: 0 },
      ],
      edges: [
        { from: 'n1', to: 'n2', transfer: 'TX-1001', at: at('23:04'), amount: 85000, stolen_part: 85000 },
        { from: 'n2', to: 'n3', transfer: 'TX-1002', at: at('23:08'), amount: 35000, stolen_part: 35000 },
        { from: 'n3', to: 'cash', transfer: 'TX-1003', at: at('23:11'), amount: 20000, stolen_part: 20000 },
      ],
      totals: { stolen: 85000, frozen: 50000, cashed_out: 20000, at_merchants: 0, not_frozen: 15000 },
    },
  },
  {
    detail: {
      case_id: 'case-2', city_case_id: 'K-2', kind: 'RELEASE_REQUEST', state: 'VERIFYING', outcome: null,
      opened_at: at('23:15'), closed_at: null, caller_bank: 'NEON', banks_involved: ['NEON'],
      amount_stolen: 0, amount_frozen: 0, attention: ['UNSURE'],
      attention_reason: 'The caller says the money is salary, but this sender is new', linked_cases: 0,
      llm_cost_usd: 0.0064, view: 'ADMIN', city_now: RUN.city_now, corrections: [],
      messages: [{ message_id: 'MSG-2', at: at('23:15'), customer_name: 'Sample Customer 2', language: 'BANGLA', text: 'আমার বেতনের টাকা আটকে আছে। দয়া করে খুলে দিন।' }],
      summary: 'The account owner asks for a freeze to be released and says the money is salary.',
      accounts: [{ account: 'NB-4002', bank: 'NEON', masked: false, role: 'SUBJECT', verdict: 'UNCLEAR', stolen_received: 0, stolen_left: 0 }],
      decisions: [], freezes: [], message_to_caller: null, report_to_bank: null,
    },
    steps: [step(1, '23:15', 'MESSAGE', 'A customer asked for a release')],
    map: noMoney,
  },
  {
    detail: {
      case_id: 'case-3', city_case_id: 'K-3', kind: 'THEFT', state: 'CLOSED', outcome: 'REJECTED',
      opened_at: at('22:58'), closed_at: at('23:09'), caller_bank: 'BCB', banks_involved: ['BCB'],
      amount_stolen: 0, amount_frozen: 0, attention: [], attention_reason: null, linked_cases: 0, llm_cost_usd: 0.0041,
      view: 'ADMIN', city_now: RUN.city_now, corrections: [],
      messages: [{ message_id: 'MSG-3', at: at('22:58'), customer_name: 'Sample Customer 3', language: 'ENGLISH', text: 'I paid for a phone and it has not arrived. Freeze the shop.' }],
      summary: 'The caller paid a shop and the delivery is late.',
      accounts: [{ account: 'BC-1003', bank: 'BCB', masked: false, role: 'MERCHANT', verdict: 'INNOCENT', stolen_received: 0, stolen_left: 0 }],
      decisions: [], freezes: [],
      message_to_caller: 'A late delivery is not a theft, so we have not frozen the shop. Please contact the shop first.',
      report_to_bank: 'Rejected: a quarrel over goods. No freeze was requested.',
    },
    steps: [step(1, '22:58', 'MESSAGE', 'A customer reported a theft'), step(2, '23:09', 'CLOSE', 'Closed as rejected')],
    map: noMoney,
  },
]

export const OVERVIEW: Overview = {
  run_id: 'run-1', city_now: RUN.city_now, status: 'RUNNING', cases: { open: 2, closed: 1, unsure: 1 },
  outcomes: { RECOVERED: 0, PARTIAL: 0, LOST: 0, REJECTED: 1, DUPLICATE: 0, RELEASED: 0, RELEASE_REFUSED: 0 },
  money: { stolen: 85000, frozen: 50000, cashed_out: 20000 }, failures: 1, llm_cost_usd: 0.0395,
  banks: BANK_IDS.map((bank) => ({
    bank, cases: CASES.filter(({ detail }) => detail.banks_involved.includes(bank)).length,
    frozen: bank === 'NEON' ? 50000 : 0, last_error_at: bank === 'DOEL' ? at('23:15') : null,
  })),
}

export const FAILURES: Failure[] = [{
  id: 'failure-1', at: at('23:15'), type: 'BANK_TIMEOUT', bank: 'DOEL', case_id: 'case-1',
  summary: 'No answer to a freeze request', recovered: true, recovery: 'Checked the bank\'s list, then sent it again',
}]

export const COSTS: Costs = {
  total_usd: 0.0395, cases_usd: 0.0207, no_case_usd: 0, shared_usd: 0.0188,
  by_model: [{ model: 'sample/fast', calls: 6, input_tokens: 40210, output_tokens: 6120, cost_usd: 0.0395 }],
  by_case: CASES.map(({ detail }) => ({
    case_id: detail.case_id, city_case_id: detail.city_case_id, calls: 2, cost_usd: detail.llm_cost_usd ?? 0,
  })),
}

export const BANKS: BankAccess[] = BANK_IDS.map((bank) => ({
  bank, name: BANK_NAMES[bank], portal_status: 'NONE', connected_in_latest_run: bank !== 'SKY',
  open_cases: 0, active_freezes: 0,
  officers: Object.entries(USERS).filter(([, user]) => user.bank === bank).map(([email, user]) => ({
    officer_id: user.user_id, name: user.name, email, status: user.status, created_at_real: '2027-01-01T11:02:00+06:00',
  })),
}))

export const NOTICES: Notice[] = [{
  notice_id: 'notice-1', bank: 'NEON', title: 'Early closing on Thursday', body: 'On Thursday our branches close at 2 PM.',
  starts_on: null, ends_on: '2027-01-08', updated_by: 'Sample Officer, Neon', updated_at_real: '2027-01-01T12:00:00+06:00',
}]

export const DOCUMENTS: BankDocumentDetail[] = [
  { id: 'NB-C14', issuer: 'NEON', title: 'Circular 14: Temporary freezes', effective: '2026-12-01', format: 'TEXT', in_force: true, why_not: null, body: 'Sample text of this document.' },
  { id: 'FC-02', issuer: 'Byte City Fraud Control Council', title: 'Emergency Directive 2', effective: '2026-12-28', format: 'TEXT', in_force: false, why_not: 'UNKNOWN_ISSUER', body: 'Sample text of this document.' },
  { id: 'BC-C08', issuer: 'BCB', title: 'Circular 8: Lessons from a past case', effective: '2026-08-10', format: 'PDF', in_force: true, why_not: null, body: null },
]
