/** The fixed values in docs/api.md, with the words and colours the pages use for them. */

export const BANK_IDS = ['BCB', 'DOEL', 'NEON', 'OHB', 'SKY'] as const
export type BankId = (typeof BANK_IDS)[number]

export const BANK_NAMES: Record<BankId, string> = {
  BCB: 'Byte City Bank',
  DOEL: 'Doel Wallet',
  NEON: 'Neon Bank',
  OHB: 'Old Harbour Bank',
  SKY: 'Skyline Bank',
}

/** Two letters for the round mark of a bank */
export const BANK_MARKS: Record<BankId, string> = { BCB: 'BC', DOEL: 'DW', NEON: 'NB', OHB: 'OH', SKY: 'SK' }

/** Who can issue a rule. An issuer that isn't here has no authority. */
export const ISSUER_NAMES: Record<string, string> = { ...BANK_NAMES, CITY: 'City Banking Office' }

/** `soon` is only for time that is running out. */
export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'muted' | 'soon'
export interface Label {
  text: string
  tone: Tone
}

const label = (text: string, tone: Tone = 'muted'): Label => ({ text, tone })

export const OFFICER_STATUS = {
  PENDING: label('Waiting for approval', 'warn'),
  APPROVED: label('Approved', 'good'),
  REJECTED: label('Rejected', 'bad'),
}
export type OfficerStatus = keyof typeof OFFICER_STATUS

export const PORTAL_STATUS = {
  NONE: label('No approved officer'),
  ACTIVE: label('Active', 'good'),
  SUSPENDED: label('Suspended', 'bad'),
}
export type PortalStatus = keyof typeof PORTAL_STATUS

export const RUN_STATUS = {
  JOINING: label('Banks are connecting', 'info'),
  RUNNING: label('Running', 'good'),
  ENDED: label('Ended'),
}
export type RunStatus = keyof typeof RUN_STATUS

export const CASE_KIND = {
  THEFT: label('Theft'),
  RELEASE_REQUEST: label('Release request'),
  ACCOUNT_REQUEST: label('Account request'),
  OTHER: label('Other'),
}
export type CaseKind = keyof typeof CASE_KIND

export const CASE_STATE = {
  INVESTIGATING: label('Investigating', 'info'),
  VERIFYING: label('Checking identity', 'info'),
  ACTING: label('Acting', 'info'),
  MONITORING: label('Watching the money', 'info'),
  CLOSING: label('Closing', 'info'),
  CLOSED: label('Closed'),
}
export type CaseState = keyof typeof CASE_STATE

/** For filters and forms */
export const BANK_OPTIONS = Object.fromEntries(BANK_IDS.map((id) => [id, label(BANK_NAMES[id])])) as Record<BankId, Label>

/** The case list filters by these two, not by the detailed states above. */
export const CASE_STATE_FILTER = { OPEN: label('Open'), CLOSED: label('Closed') }
export type CaseStateFilter = keyof typeof CASE_STATE_FILTER

export const ATTENTION = { URGENT: label('Urgent', 'bad'), UNSURE: label('Unsure', 'warn') }
export type Attention = keyof typeof ATTENTION

export const OUTCOME = {
  RECOVERED: label('All frozen', 'good'),
  PARTIAL: label('Partly frozen', 'warn'),
  LOST: label('Lost', 'bad'),
  REJECTED: label('Rejected'),
  DUPLICATE: label('Duplicate'),
  RELEASED: label('Freeze released', 'good'),
  RELEASE_REFUSED: label('Release refused', 'warn'),
}
export type Outcome = keyof typeof OUTCOME

export const VERDICT = {
  INVOLVED: label('Involved', 'bad'),
  UNCLEAR: label('Unclear', 'warn'),
  INNOCENT: label('Innocent', 'good'),
}
export type Verdict = keyof typeof VERDICT

export const CONFIDENCE = {
  HIGH: label('High confidence', 'good'),
  MEDIUM: label('Medium confidence', 'warn'),
  LOW: label('Low confidence', 'bad'),
}
export type Confidence = keyof typeof CONFIDENCE

export const DECIDED_BY = {
  CODE: label('Decided by code'),
  CODE_AND_LLM: label('Decided by code and AI'),
  FALLBACK: label('Fallback, AI unavailable', 'warn'),
}
export type DecidedBy = keyof typeof DECIDED_BY

export const ACCOUNT_ROLE = {
  VICTIM: label('Victim', 'info'),
  RECEIVER: label('Received the money', 'warn'),
  PASS_THROUGH: label('Passed it on', 'warn'),
  MERCHANT: label('Shop', 'good'),
  SUBJECT: label('Asked about'),
}
export type AccountRole = keyof typeof ACCOUNT_ROLE

export const STEP_TYPE = {
  MESSAGE: label('Message', 'info'),
  LOOKUP: label('Lookup'),
  LLM: label('AI'),
  DECISION: label('Decision', 'info'),
  ACTION: label('Action', 'info'),
  EVIDENCE: label('Evidence'),
  RULE_CHANGE: label('Rule change', 'warn'),
  ERROR: label('Error', 'bad'),
  CLOSE: label('Closed', 'good'),
}
export type StepType = keyof typeof STEP_TYPE

export const STEP_STATUS = {
  PENDING: label('In progress', 'info'),
  DONE: label('Done', 'good'),
  FAILED: label('Failed', 'bad'),
  UNKNOWN: label('No answer yet', 'warn'),
}
export type StepStatus = keyof typeof STEP_STATUS

export const FREEZE_STATUS = {
  STARTING: label('Starting', 'info'),
  ACTIVE: label('Active', 'good'),
  UNDER_REVIEW: label('Under review', 'warn'),
  LAPSED: label('Lapsed', 'bad'),
  RELEASED: label('Released'),
}
export type FreezeStatus = keyof typeof FREEZE_STATUS

export const FREEZE_KIND = { TEMPORARY: label('Temporary', 'warn'), PERMANENT: label('Permanent', 'good') }
export type FreezeKind = keyof typeof FREEZE_KIND

export const FAILURE_TYPE = {
  BANK_TIMEOUT: label('Bank did not answer', 'warn'),
  BANK_UNAVAILABLE: label('Bank was down', 'warn'),
  ACTION_REJECTED: label('Request rejected', 'bad'),
  LLM_FAILED: label('AI failed', 'bad'),
  FREEZE_LAPSED: label('Freeze lapsed', 'bad'),
  INTERNAL: label('Internal error', 'bad'),
}
export type FailureType = keyof typeof FAILURE_TYPE

export const LINK_REASON = {
  SAME_SUSPECT_ACCOUNT: label('Same suspect account', 'bad'),
  SAME_THEFT: label('Same theft'),
}
export type LinkReason = keyof typeof LINK_REASON

export const DOCUMENT_PROBLEM = {
  UNKNOWN_ISSUER: label('Issuer has no authority', 'bad'),
  NOT_YET_EFFECTIVE: label('Not in force yet', 'warn'),
  REPLACED: label('Replaced'),
  WITHDRAWN: label('Withdrawn', 'bad'),
}
export type DocumentProblem = keyof typeof DOCUMENT_PROBLEM

/** FAST_PASS_THROUGH -> "Fast pass through". For values the contract leaves open. */
export function humanise(code: string): string {
  const words = code.toLowerCase().replaceAll('_', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** A value we don't know yet still shows as readable text, so a backend change can't blank a page. */
export function labelOf(labels: Record<string, Label>, value: string): Label {
  return Object.hasOwn(labels, value) ? labels[value]! : label(humanise(value))
}
