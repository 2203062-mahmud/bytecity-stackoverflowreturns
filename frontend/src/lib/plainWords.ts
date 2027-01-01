import { humanise } from './domain'

const KNOWN: Record<string, string> = {
  WATCH_ACCOUNT: 'Started watching an account',
  ASK_CALLER: 'Asked the caller a question',
  SEND_CODE: 'Sent a code to check who the caller is',
  REQUEST_FREEZE: 'Asked the bank for a freeze',
  CONFIRM_FREEZE: 'Asked the bank to keep the freeze',
  RELEASE_FREEZE: 'Asked the bank to release the freeze',
  ESCALATE: 'Asked a bank officer for approval',
  LIST_REQUESTS: "Checked the bank's list of requests",
}
const CODE = /\b[A-Z]{2,}(?:_[A-Z]+)+\b/g

/** Turns codes such as REQUEST_FREEZE into words, and leaves every other text and number as it is. */
export function plainWords(text: string): string {
  if (/^[A-Z][A-Z_]+$/.test(text)) return KNOWN[text] ?? humanise(text)
  return text.replace(CODE, (code) => humanise(code).toLowerCase())
}
